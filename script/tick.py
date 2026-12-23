"""MiniQMT/QMT 本地 tick（分笔）.dat 解析。

文件布局（2026-12 实测：RustFS qmt 桶 2026-06~12 抽样 + 本仓 2025-05 样本）::

    [文件头 32B，仅新格式有] + N × 144B 定长记录（小端，36 × uint32）

- 文件头无魔数、逐文件不同（疑似哈希/MAC），只能按结构判定：新格式 ``len % 144 == 32``，
  旧格式 ``len % 144 == 0``；再用「时间戳步长恒为整秒」做结构校验兜底。
- 记录 36 个 u32（下标即 4 字节字的偏移）：

  ====  =======================  ==========================================================
  字    列                       含义
  ====  =======================  ==========================================================
  w0    raw_qmt_timestamp        毫秒。日基准逐日任意变化（无公式），只能靠文件内结构锚定，
                                见 :func:`estimate_daily_base`
  w1    qmt_status_field_1_raw   未解码
  w2    last_price               ×1000 定点；集合竞价期间为 0
  w3    qmt_status_field_2_raw   未解码
  w4    amount_raw               累计成交额（元），uint32，超 2^32 回绕；``amount`` 为还原值
  w5    qmt_w05_raw              未解码
  w6    volume                  累计成交量（手）
  w7    market_phase_status      12=集合竞价 13=连续竞价 14/15/18=其它交易阶段；
                                22/23=盘后固定价格交易（另起一套计数器，末条 phase 15 回到
                                全天总量）。旧格式与指数文件恒 0
  w8    qmt_w08_raw              未解码
  w9    transactionNum           成交笔数（会话内单调不减、盘后计数器归零；未对照官方文档）
  w10   qmt_w10_raw              未解码（ETF 上非零）
  w11   open                     当日开盘价 ×1000
  w12   high                     当日最高价 ×1000
  w13   low                      当日最低价 ×1000
  w14   qmt_w14_raw              未解码
  w15   last_close              ×1000 定点
  w16   askPrice[0..4]           ×1000 定点
  w21   askVol[0..4]
  w26   bidPrice[0..4]           ×1000 定点
  w31   bidVol[0..4]
  ====  =======================  ==========================================================

36 个字全部有列：认识的用语义名，不认识的以 ``qmt_wNN_raw`` 原样保留，记录级无损。
"""
import logging
import os
import sys
from typing import List, Optional, Tuple

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

RECORD_SIZE: int = 144           # 每条 tick 记录的字节数（36 × uint32）
HEADER_SIZE: int = 32            # 新格式文件头
WORD_COUNT: int = RECORD_SIZE // 4
PRICE_SCALE: float = 1000.0      # 价格缩放因子，原始价格需要除以1000
_U32: int = 1 << 32

# 集合竞价相位码（旧格式相位恒 0，同样视为从集合竞价起算）
_CALL_AUCTION_PHASE_CODES: List[int] = [12, 0]
# 盘后固定价格交易：amount / volume / 笔数另起一套计数器，不当成回绕
_AFTER_HOURS_PHASES: Tuple[int, ...] = (22, 23)

# 单记录结构校验用：价格字段（×1000）的上界，10 万元；记录里存价格的字的下标
_PRICE_PLAUSIBLE_MAX: int = 100_000 * 1000
_PRICE_WORDS: List[int] = [2, 11, 12, 13, 15, 16, 17, 18, 19, 20, 26, 27, 28, 29, 30]
# 多记录结构校验用：前若干条相邻时间戳中，「递增、整秒、不跨日」的步长至少占这个比例
_STREAM_STEP_OK_RATIO: float = 0.9

# 时间锚点（自午夜起的毫秒）。开盘/午休空档是文件内唯一可靠的时钟参照
_AUCTION_OPEN_MS: int = 9 * 3_600_000 + 15 * 60_000     # 09:15:00 集合竞价开始
_CONT_OPEN_MS: int = 9 * 3_600_000 + 30 * 60_000       # 09:30:00 连续竞价开始
_PM_OPEN_MS: int = 13 * 3_600_000                      # 13:00:00 午后开盘
_OPEN_GAP_MS: Tuple[int, int] = (240_000, 400_000)     # 09:25 集合竞价收盘 -> 09:30（~300s）
_LUNCH_GAP_MS: Tuple[int, int] = (5_000_000, 5_800_000)  # 午休（~5400s）
_OPEN_WINDOW_MS: int = 2_400_000                       # 开盘空档只可能出现在文件头 40 分钟内
_MAX_LUNCH_CANDIDATES: int = 4
_LUNCH_TOL_MS: int = 120_000                           # 午休空档落位到 13:00:00 的容差
# 锚定后整段 tick 须像交易日：落在 06:00–15:45 内（指数盘前记录 08:50 起，盘后记录最晚 ~15:35），
# 且午休时段 (11:31, 12:59) 里没有 tick
_DAY_FIRST_MS: int = 6 * 3_600_000
_DAY_LAST_MS: int = 15 * 3_600_000 + 45 * 60_000
_LUNCH_BREAK_START_MS: int = 11 * 3_600_000 + 31 * 60_000
_LUNCH_BREAK_END_MS: int = 12 * 3_600_000 + 59 * 60_000

COLUMNS: List[str] = [
    "date", "raw_qmt_timestamp", "time", "sec_of_day",
    "last_price", "open", "high", "low", "last_close",
    "amount", "amount_raw", "volume", "pvolume", "tickvol",
    "market_phase_status", "stockStatus",
    "qmt_status_field_1_raw", "qmt_status_field_2_raw", "lastSettlementPrice",
    "askPrice", "bidPrice", "askVol", "bidVol",
    "settlementPrice", "transactionNum", "pe",
    "qmt_w05_raw", "qmt_w08_raw", "qmt_w10_raw", "qmt_w14_raw",
]


def _gap_hits(ts: np.ndarray, window: Tuple[int, int], max_elapsed: Optional[int] = None) -> np.ndarray:
    """长度落在 window 内的相邻空档位置（第 i 与 i+1 条之间 → i）。max_elapsed 限定空档起点距文件头的距离。"""
    gaps = np.diff(ts)
    lo, hi = window
    mask = (gaps >= lo) & (gaps <= hi)
    if max_elapsed is not None:
        mask &= (ts[:-1] - ts[0]) <= max_elapsed
    return np.flatnonzero(mask)


def _fits_trading_day(ts: np.ndarray, base: int) -> bool:
    """按 base 锚定后的整段 tick 是否像一个交易日（见 _DAY_* / _LUNCH_BREAK_* 注释）。"""
    rel = ts - base
    if rel[0] < _DAY_FIRST_MS or rel[-1] > _DAY_LAST_MS:
        return False
    return not bool(np.any((rel > _LUNCH_BREAK_START_MS) & (rel < _LUNCH_BREAK_END_MS)))


def _lunch_consistent(ts: np.ndarray, base: int) -> bool:
    """锚定后文件若跨过 13:00，应有一个午休空档之后的 tick 落在 13:00:00 附近。"""
    if ts[-1] - base < _PM_OPEN_MS:
        return True
    return any(abs(int(ts[h + 1] - base) - _PM_OPEN_MS) <= _LUNCH_TOL_MS for h in _gap_hits(ts, _LUNCH_GAP_MS))


def estimate_daily_base(raw_ts, phases=None) -> Tuple[int, str]:
    """估计当日 0 点对应的 raw_qmt_timestamp（毫秒）。

    QMT 的时间戳基准逐日任意变化，没有公式，只能靠文件内的结构锚定：

    - ``open``：第一个 ~300 秒空档之后的 tick = 09:30:00（09:25 集合竞价收盘到连续竞价开始）。
    - ``lunch``：没有开盘空档时，用午休空档之后的 tick = 13:00:00。
    - ``first``：没有可用空档的兜底——首条 tick 在集合竞价（或相位未知）时视作 09:15:00，
      否则视作 09:30:00。这是推测，盘中 09:25 之前的半截文件会走到这里。

    候选锚点须让整段 tick 像一个交易日，跨过午后的文件还要有午休空档对得上 13:00:00：
    文件头缺失时盘中停牌可能被误认成开盘/午休空档，错位的时间在这里被挡回 ``first``。

    Args:
        raw_ts: raw_qmt_timestamp 序列（按文件顺序）。
        phases: 可选，对应的 market_phase_status 序列，仅 ``first`` 分支用到。

    Returns:
        (base_ms, anchor)，anchor ∈ {``open``, ``lunch``, ``first``}。
    """
    ts = np.asarray(raw_ts, dtype=np.int64)
    candidates = []
    if ts.size >= 2:
        # 开盘空档只可能出现在文件头 40 分钟内：盘中临时停牌造成的长空档不能被当成开盘
        for h in _gap_hits(ts, _OPEN_GAP_MS, _OPEN_WINDOW_MS)[:1]:
            candidates.append((int(ts[h + 1] - _CONT_OPEN_MS), "open"))
        for h in _gap_hits(ts, _LUNCH_GAP_MS)[:_MAX_LUNCH_CANDIDATES]:
            candidates.append((int(ts[h + 1] - _PM_OPEN_MS), "lunch"))
    in_day = [c for c in candidates if _fits_trading_day(ts, c[0])]
    if in_day:
        for base, anchor in in_day:
            if _lunch_consistent(ts, base):
                return base, anchor
        return in_day[0]
    in_auction = phases is None or not len(phases) or int(phases[0]) in _CALL_AUCTION_PHASE_CODES
    return int(ts[0]) - (_AUCTION_OPEN_MS if in_auction else _CONT_OPEN_MS), "first"


def _looks_like_tick_stream(raw: bytes, offset: int) -> bool:
    """结构校验：前若干条记录的时间戳必须递增且步长为整秒（QMT tick 步长 1~9 秒）。

    错位的流里 w0 落在别的字段上（带头文件按偏移 0 切时落到恒 0 的保留字），步长不满足。
    """
    n = (len(raw) - offset) // RECORD_SIZE
    if n == 0:
        return False
    m = min(n, 64)
    words = np.frombuffer(raw, dtype="<u4", count=m * WORD_COUNT, offset=offset).reshape(m, WORD_COUNT)
    if n == 1:
        # 只有一条记录时没有步长可查，退而看记录自身像不像 tick：时间戳非零、价格字段不越界
        # （错位后 w0/w2 落到文件头或相邻字段上，量级完全不同）
        return bool(words[0, 0] > 0 and (words[0, _PRICE_WORDS] < _PRICE_PLAUSIBLE_MAX).all())
    ts = words[:, 0]
    step = np.diff(ts.astype(np.int64))
    ok = (step > 0) & (step % 1000 == 0) & (step < 86_400_000)
    return bool(ok.mean() >= _STREAM_STEP_OK_RATIO)


def _record_offset(raw: bytes) -> int:
    """记录区起始偏移：HEADER_SIZE（带头的新格式）或 0（旧格式）。"""
    size = len(raw)
    rem = size % RECORD_SIZE
    if rem == HEADER_SIZE:
        candidates = (HEADER_SIZE, 0)
    else:
        # 旧格式（rem == 0）与残尾文件（其它余数）：先按无头试，再按带头试
        candidates = (0, HEADER_SIZE)
    for offset in candidates:
        if size - offset >= RECORD_SIZE and _looks_like_tick_stream(raw, offset):
            return offset
    offset = HEADER_SIZE if rem == HEADER_SIZE else 0
    if size - offset >= RECORD_SIZE:
        logger.warning("tick 记录区结构校验未通过，按长度特征取偏移 %d（文件 %d 字节）", offset, size)
    return offset


def _unwrap_amount(amount_raw, volume, phases) -> np.ndarray:
    """uint32 回绕还原 → 累计成交额（元，float64）。

    文件里有两套计数器，按相位区分：
    - 当日主计数器：其余相位全天累计，raw 回落就是回绕，加 2^32。
    - 独立计数器：盘后固定价格交易（相位 22/23）的 amount / volume 从头另起一套，不是回绕。
      相位未知的文件（旧格式恒 0）退回看 volume：低于此前峰值即视为独立计数器。

    局限：文件若不从头起算而首条 raw 已经回绕过，回绕次数无从得知——``amount_raw`` 保留原值。
    """
    raw = np.asarray(amount_raw, dtype=np.int64)
    vol = np.asarray(volume, dtype=np.int64)
    ph = np.asarray(phases, dtype=np.int64)
    out = np.empty(raw.size, dtype=np.float64)
    day_wraps, day_prev, max_vol = 0, None, -1
    sub_wraps, sub_prev, sub_prev_vol = 0, None, None
    for i in range(raw.size):
        a, v, p = int(raw[i]), int(vol[i]), int(ph[i])
        if p not in _AFTER_HOURS_PHASES and v >= max_vol:
            if day_prev is not None and a < day_prev:
                day_wraps += 1
            out[i] = a + day_wraps * _U32
            day_prev, max_vol = a, v
            sub_prev = sub_prev_vol = None
        else:
            if sub_prev is None or v < sub_prev_vol:
                sub_wraps = 0      # 独立计数器重新起算
            elif a < sub_prev:
                sub_wraps += 1
            out[i] = a + sub_wraps * _U32
            sub_prev, sub_prev_vol = a, v
    return out


def decode_ticks(raw: bytes, date_str: str) -> pd.DataFrame:
    """解码 tick 文件内容。无完整记录时返回空 DataFrame（带列）。"""
    offset = _record_offset(raw)
    n = (len(raw) - offset) // RECORD_SIZE
    if n <= 0:
        return pd.DataFrame(columns=COLUMNS)
    words = np.frombuffer(raw, dtype="<u4", count=n * WORD_COUNT, offset=offset)
    words = words.reshape(n, WORD_COUNT).astype(np.int64)

    ts = words[:, 0]
    base, anchor = estimate_daily_base(ts, words[:, 7])
    if anchor == "first":
        logger.warning("tick 时间锚点退化为首条记录推测（无开盘/午休空档）: %s", date_str)
    sec = (ts - base) // 1000
    hh, mm, ss = sec // 3600 % 24, sec // 60 % 60, sec % 60

    data: dict = {
        "date": date_str,
        "raw_qmt_timestamp": ts,
        "time": ["%02d:%02d:%02d" % t for t in zip(hh, mm, ss)],
        "sec_of_day": (ts - base) / 1000.0,
        "last_price": words[:, 2] / PRICE_SCALE,
        "amount": _unwrap_amount(words[:, 4], words[:, 6], words[:, 7]),
        "amount_raw": words[:, 4],
        "volume": words[:, 6],
        "market_phase_status": words[:, 7],
        "last_close": words[:, 15] / PRICE_SCALE,
        "askPrice": (words[:, 16:21] / PRICE_SCALE).tolist(),
        "bidPrice": (words[:, 26:31] / PRICE_SCALE).tolist(),
        "askVol": words[:, 21:26].tolist(),
        "bidVol": words[:, 31:36].tolist(),
        "open": words[:, 11] / PRICE_SCALE,
        "high": words[:, 12] / PRICE_SCALE,
        "low": words[:, 13] / PRICE_SCALE,
        "transactionNum": words[:, 9],
        "qmt_status_field_1_raw": words[:, 1],
        "qmt_status_field_2_raw": words[:, 3],
        "qmt_w05_raw": words[:, 5],
        "qmt_w08_raw": words[:, 8],
        "qmt_w10_raw": words[:, 10],
        "qmt_w14_raw": words[:, 14],
        # 旧解析器就有的占位列：当前记录布局里没有对应字段，数值无意义。
        # qmt_service 把整张表分页展示，列保留以免改变返回结构
        "pvolume": 0,
        "tickvol": 0,
        "stockStatus": 0,
        "lastSettlementPrice": np.nan,
        "settlementPrice": np.nan,
        "pe": np.nan,
    }
    df = pd.DataFrame(data)
    df.attrs["time_anchor"] = anchor
    return df[COLUMNS]


def parse_ticks(path: str) -> Optional[pd.DataFrame]:
    """解析 miniqmt 的 tick 数据文件 (.dat) 并返回一个 Pandas DataFrame。

    列含义见模块文档。``date`` 取文件名首段（``20261210.dat`` → ``"20261210"``）；
    ``time`` / ``sec_of_day`` 由 :func:`estimate_daily_base` 锚定。

    Args:
        path (str): tick 数据文件路径，必须是 .dat 格式

    Returns:
        Optional[pd.DataFrame]: 解析成功返回 DataFrame（无完整记录时为空表）；
                文件不存在 / 读取失败返回 None

    Raises:
        TypeError: 当 path 不是字符串时
        ValueError: 当文件路径为空或格式不正确时
    """
    # 参数校验
    if not isinstance(path, str):
        raise TypeError(f"path必须是字符串类型，当前类型: {type(path)}")
    if not path.strip():
        raise ValueError("文件路径不能为空")
    if not path.lower().endswith(".dat"):
        raise ValueError("文件必须是.dat格式")

    if not os.path.exists(path):
        logger.error("文件 %s 不存在", path)
        return None

    # 从文件名提取日期信息
    date_str: str = os.path.basename(path).split(".")[0]
    try:
        with open(path, "rb") as f:
            raw = f.read()
    except OSError as e:
        logger.error("读取文件 %s 失败: %s", path, e)
        return None

    try:
        return decode_ticks(raw, date_str)
    except Exception as e:  # noqa: BLE001  与旧实现一致：解析异常不外抛
        logger.error("解析文件 %s 时发生错误: %s", path, e)
        return None


if __name__ == "__main__":
    # 快速 CLI：解析并打印首尾记录
    file_to_parse = sys.argv[1] if len(sys.argv) > 1 else "/mnt/data/trade/qmtdata/datadir/SZ/0/000001/20250606.dat"
    df_ticks = parse_ticks(file_to_parse)

    if df_ticks is not None and not df_ticks.empty:
        print(f"解析器: 成功解析 {len(df_ticks)} 条tick数据（时间锚点 {df_ticks.attrs.get('time_anchor')}）。")
        pd.set_option('display.max_columns', None)
        pd.set_option('display.width', 1000)

        print("DataFrame 前5行:")
        print(df_ticks.head())
        print("\nDataFrame 后5行:")
        print(df_ticks.tail())
    else:
        print("解析器: 未能解析数据或文件为空。")
