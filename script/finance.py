"""
QMT 财务数据 (.DAT) 解析器

参照 FINANCE.md 二进制格式规范，支持 7001-7008 类型。
所有数据采用小端序 (Little-Endian)，定长记录格式。
"""

import struct
import os
import math
from typing import Optional, Dict, Any, List

import pandas as pd

# ============================================================
# 财务类型定义
# ============================================================

FINANCE_TYPE_MAP: Dict[str, Dict[str, Any]] = {
    "7001": {"name": "资产负债表", "stride": 1264, "num_columns": 156},
    "7002": {"name": "利润表", "stride": 664, "num_columns": 80},
    "7003": {"name": "现金流量表", "stride": 920, "num_columns": 111},
    "7004": {"name": "股本结构", "stride": 56, "num_columns": 4},
    "7005": {"name": "股东户数", "stride": 64, "num_columns": 6},
    "7006": {"name": "十大流通股东", "stride": 416, "num_columns": 5},
    "7007": {"name": "十大股东", "stride": 416, "num_columns": 5},
    "7008": {"name": "财务比率", "stride": 344, "num_columns": 41},
}

COLUMN_NAMES: Dict[str, List[str]] = {
    # 7001 (156 列)
    "7001": [
        "internal_shoule_recv",
        "fixed_capital_clearance",
        "should_pay_money",
        "settlement_payment",
        "receivable_premium",
        "accounts_receivable_reinsurance",
        "reinsurance_contract_reserve",
        "dividends_payable",
        "tax_rebate_for_export",
        "subsidies_receivable",
        "deposit_receivable",
        "apportioned_cost",
        "profit_and_current_assets_with_deal",
        "current_assets_one_year",
        "long_term_receivables",
        "other_long_term_investments",
        "original_value_of_fixed_assets",
        "net_value_of_fixed_assets",
        "depreciation_reserves_of_fixed_assets",
        "productive_biological_assets",
        "public_welfare_biological_assets",
        "oil_and_gas_assets",
        "development_expenditure",
        "right_of_split_share_distribution",
        "other_non_mobile_assets",
        "handling_fee_and_commission",
        "other_payables",
        "margin_payable",
        "internal_accounts_payable",
        "advance_cost",
        "insurance_contract_reserve",
        "broker_buying_and_selling_securities",
        "acting_underwriting_securities",
        "international_ticket_settlement",
        "domestic_ticket_settlement",
        "deferred_income",
        "short_term_bonds_payable",
        "long_term_deferred_income",
        "undetermined_investment_losses",
        "quasi_distribution_of_cash_dividends",
        "provisions_not",
        "cust_bank_dep",
        "provisions",
        "less_tsy_stk",
        "cash_equivalents",
        "loans_to_oth_banks",
        "tradable_fin_assets",
        "derivative_fin_assets",
        "bill_receivable",
        "account_receivable",
        "advance_payment",
        "int_rcv",
        "other_receivable",
        "red_monetary_cap_for_sale",
        "agency_bus_assets",
        "inventories",
        "other_current_assets",
        "total_current_assets",
        "loans_and_adv_granted",
        "fin_assets_avail_for_sale",
        "held_to_mty_invest",
        "long_term_eqy_invest",
        "invest_real_estate",
        "accumulated_depreciation",
        "fix_assets",
        "constru_in_process",
        "construction_materials",
        "long_term_liabilities",
        "intang_assets",
        "goodwill",
        "long_deferred_expense",
        "deferred_tax_assets",
        "total_non_current_assets",
        "tot_assets",
        "shortterm_loan",
        "borrow_central_bank",
        "loans_oth_banks",
        "tradable_fin_liab",
        "derivative_fin_liab",
        "notes_payable",
        "accounts_payable",
        "advance_peceipts",
        "fund_sales_fin_assets_rp",
        "empl_ben_payable",
        "taxes_surcharges_payable",
        "int_payable",
        "dividend_payable",
        "other_payable",
        "non_current_liability_in_one_year",
        "other_current_liability",
        "total_current_liability",
        "long_term_loans",
        "bonds_payable",
        "longterm_account_payable",
        "grants_received",
        "deferred_tax_liab",
        "other_non_current_liabilities",
        "non_current_liabilities",
        "tot_liab",
        "cap_stk",
        "cap_rsrv",
        "specific_reserves",
        "surplus_rsrv",
        "prov_nom_risks",
        "undistributed_profit",
        "cnvd_diff_foreign_curr_stat",
        "tot_shrhldr_eqy_excl_min_int",
        "minority_int",
        "total_equity",
        "tot_liab_shrhldr_eqy",
        "inventory_depreciation_reserve",
        "current_ratio",
        "m_cashAdepositsCentralBank",
        "m_nobleMetal",
        "m_depositsOtherFinancialInstitutions",
        "m_currentInvestment",
        "m_redemptoryMonetaryCapitalSale",
        "m_netAmountSubrogation",
        "m_refundableDeposits",
        "m_netAmountLoanPledged",
        "m_fixedTimeDeposit",
        "m_netLongtermDebtInvestments",
        "m_permanentInvestment",
        "m_depositForcapitalRecognizance",
        "m_netBalConstructionProgress",
        "m_separateAccountAssets",
        "m_capitalInvicariousBussiness",
        "m_otherAssets",
        "m_depositsWithBanksOtherFinancialIns",
        "m_indemnityPayable",
        "m_policyDividendPayable",
        "m_guaranteeInvestmentFunds",
        "m_premiumsReceivedAdvance",
        "m_insuranceLiabilities",
        "m_liabilitiesIndependentAccounts",
        "m_liabilitiesVicariousBusiness",
        "m_otherLiablities",
        "m_capitalPremium",
        "m_petainedProfit",
        "m_provisionTransactionRisk",
        "m_otherReserves",
        "__extra_141",
        "__extra_142",
        "__extra_143",
        "__extra_144",
        "__extra_145",
        "__extra_146",
        "__extra_147",
        "__extra_148",
        "__extra_149",
        "__extra_150",
        "__extra_151",
        "__extra_152",
        "__extra_153",
        "__extra_154",
        "__extra_155",
    ],
    # 7002 (80 列)
    "7002": [
        "revenue_inc",
        "earned_premium",
        "real_estate_sales_income",
        "total_operating_cost",
        "real_estate_sales_cost",
        "research_expenses",
        "surrender_value",
        "net_payments",
        "net_withdrawal_ins_con_res",
        "policy_dividend_expenses",
        "reinsurance_cost",
        "change_income_fair_value",
        "futures_loss",
        "trust_income",
        "subsidize_revenue",
        "other_business_profits",
        "net_profit_excl_merged_int_inc",
        "int_inc",
        "handling_chrg_comm_inc",
        "less_handling_chrg_comm_exp",
        "other_bus_cost",
        "plus_net_gain_fx_trans",
        "il_net_loss_disp_noncur_asset",
        "inc_tax",
        "unconfirmed_invest_loss",
        "net_profit_excl_min_int_inc",
        "less_int_exp",
        "other_bus_inc",
        "revenue",
        "total_expense",
        "less_taxes_surcharges_ops",
        "sale_expense",
        "less_gerl_admin_exp",
        "financial_expense",
        "less_impair_loss_assets",
        "plus_net_invest_inc",
        "incl_inc_invest_assoc_jv_entp",
        "oper_profit",
        "plus_non_oper_rev",
        "less_non_oper_exp",
        "tot_profit",
        "net_profit_incl_min_int_inc",
        "net_profit_incl_min_int_inc_after",
        "minority_int_inc",
        "s_fa_eps_basic",
        "s_fa_eps_diluted",
        "total_income",
        "total_income_minority",
        "other_compreh_inc",
        "operating_revenue",
        "cost_of_goods_sold",
        "m_netinterestIncome",
        "m_netFeesCommissions",
        "m_insuranceBusiness",
        "m_separatePremium",
        "m_asideReservesUndueLiabilities",
        "m_paymentsInsuranceClaims",
        "m_amortizedCompensationExpenses",
        "m_netReserveInsuranceLiability",
        "m_policyReserve",
        "m_amortizeInsuranceReserve",
        "m_nsuranceFeesCommissionExpenses",
        "m_operationAdministrativeExpense",
        "m_amortizedReinsuranceExpenditure",
        "m_netProfitLossdisposalNonassets",
        "m_otherItemsAffectingNetProfit",
        "__extra_66",
        "__extra_67",
        "__extra_68",
        "__extra_69",
        "__extra_70",
        "__extra_71",
        "__extra_72",
        "__extra_73",
        "__extra_74",
        "__extra_75",
        "__extra_76",
        "__extra_77",
        "__extra_78",
        "__extra_79",
    ],
    # 7003 (111 列)
    "7003": [
        "cash_received_ori_ins_contract_pre",
        "net_cash_received_rei_ope",
        "net_increase_insured_funds",
        "net_increase_in_disposal",
        "cash_for_interest",
        "net_increase_in_repurchase_funds",
        "cash_for_payment_original_insurance",
        "cash_payment_policy_dividends",
        "disposal_other_business_units",
        "net_cash_deal_subcompany",
        "cash_received_from_pledges",
        "cash_paid_for_investments",
        "net_increase_in_pledged_loans",
        "cash_paid_by_subsidiaries",
        "increase_in_cash_paid",
        "fix_intan_other_asset_dispo_cash_payment",
        "cash_from_mino_s_invest_sub",
        "cass_received_sub_abs",
        "cass_received_sub_investments",
        "minority_shareholder_profit_loss",
        "unrecognized_investment_losses",
        "ncrease_deferred_income",
        "projected_liability",
        "increase_operational_payables",
        "reduction_outstanding_amounts_less",
        "reduction_outstanding_amounts_more",
        "goods_sale_and_service_render_cash",
        "net_incr_dep_cob",
        "net_incr_loans_central_bank",
        "net_incr_fund_borr_ofi",
        "net_incr_fund_borr_ofi",
        "tax_levy_refund",
        "cash_paid_invest",
        "other_cash_pay_ral_inv_act",
        "other_cash_recp_ral_oper_act",
        "stot_cash_inflows_oper_act",
        "goods_and_services_cash_paid",
        "net_incr_clients_loan_adv",
        "net_incr_dep_cbob",
        "handling_chrg_paid",
        "cash_pay_beh_empl",
        "pay_all_typ_tax",
        "other_cash_pay_ral_oper_act",
        "stot_cash_outflows_oper_act",
        "net_cash_flows_oper_act",
        "cash_recp_disp_withdrwl_invest",
        "cash_recp_return_invest",
        "net_cash_recp_disp_fiolta",
        "other_cash_recp_ral_inv_act",
        "stot_cash_inflows_inv_act",
        "cash_pay_acq_const_fiolta",
        "stot_cash_outflows_inv_act",
        "net_cash_flows_inv_act",
        "cash_recp_cap_contrib",
        "cash_recp_borrow",
        "proc_issue_bonds",
        "other_cash_recp_ral_fnc_act",
        "stot_cash_inflows_fnc_act",
        "cash_prepay_amt_borr",
        "cash_pay_dist_dpcp_int_exp",
        "other_cash_pay_ral_fnc_act",
        "stot_cash_outflows_fnc_act",
        "net_cash_flows_fnc_act",
        "eff_fx_flu_cash",
        "net_incr_cash_cash_equ",
        "cash_cash_equ_beg_period",
        "cash_cash_equ_end_period",
        "net_profit",
        "plus_prov_depr_assets",
        "depr_fa_coga_dpba",
        "amort_intang_assets",
        "amort_lt_deferred_exp",
        "decr_deferred_exp",
        "incr_acc_exp",
        "loss_disp_fiolta",
        "loss_scr_fa",
        "loss_fv_chg",
        "fin_exp",
        "invest_loss",
        "decr_deferred_inc_tax_assets",
        "incr_deferred_inc_tax_liab",
        "decr_inventories",
        "decr_oper_payable",
        "others",
        "im_net_cash_flows_oper_act",
        "conv_debt_into_cap",
        "conv_corp_bonds_due_within_1y",
        "fa_fnc_leases",
        "end_bal_cash",
        "less_beg_bal_cash",
        "plus_end_bal_cash_equ",
        "less_beg_bal_cash_equ",
        "im_net_incr_cash_cash_equ",
        "m_netDecreaseUnwindingFunds",
        "m_netReductionPurchaseRebates",
        "m_netIncreaseDepositsBanks",
        "m_netCashReinsuranceBusiness",
        "m_netReductionDeposInveFunds",
        "m_netIncreaseUnwindingFunds",
        "m_netReductionAmountBorrowedFunds",
        "m_netReductionSaleRepurchaseProceeds",
        "m_paymentOtherCashRelated",
        "m_cashOutFlowsInvesactivities",
        "m_absorbCashEquityInv",
        "m_otherImpactsOnCash",
        "m_addOperatingReceivableItems",
        "__extra_106",
        "__extra_107",
        "__extra_108",
        "__extra_109",
        "__extra_110",
    ],
    # 7008 (41 列)
    "7008": [
        "s_fa_ocfps",
        "s_fa_bps",
        "s_fa_eps_basic",
        "s_fa_eps_diluted",
        "s_fa_undistributedps",
        "s_fa_surpluscapitalps",
        "adjusted_earnings_per_share",
        "du_return_on_equity",
        "sales_gross_profit",
        "inc_revenue_rate",
        "du_profit_rate",
        "inc_net_profit_rate",
        "adjusted_net_profit_rate",
        "inc_total_revenue_annual",
        "inc_net_profit_to_shareholders_annual",
        "adjusted_profit_to_profit_annual",
        "equity_roe",
        "net_roe",
        "total_roe",
        "gross_profit",
        "net_profit",
        "actual_tax_rate",
        "pre_pay_operate_income",
        "sales_cash_flow",
        "pre_pay_operate_income",
        "sales_cash_flow",
        "gear_ratio",
        "inventory_turnover",
        "m_anntime",
        "m_timetag",
        "inc_revenue",
        "inc_gross_profit",
        "inc_profit_before_tax",
        "du_profit",
        "inc_net_profit",
        "adjusted_net_profit",
        "__extra_36",
        "__extra_37",
        "__extra_38",
        "__extra_39",
        "__extra_40",
    ],
}

# 有效时间戳范围 (1990年 - 2050年, 毫秒)
_MIN_VALID_TS: int = 631_152_000_000
_MAX_VALID_TS: int = 2_524_608_000_000

# QMT NaN 标记 (IEEE 754)
_QMT_NAN_HEX: int = 0x7FEFFFFFFFFFFFFF


def _is_valid_timestamp(ts_ms: int) -> bool:
    """检查毫秒级时间戳是否在有效范围内"""
    return _MIN_VALID_TS <= ts_ms <= _MAX_VALID_TS


def _read_f64_or_nan(raw_bytes: bytes) -> Optional[float]:
    """读取 8 字节 double，如果是 QMT NaN 标记则返回 None"""
    value = struct.unpack("<d", raw_bytes)[0]
    raw_int = struct.unpack("<Q", raw_bytes)[0]
    if raw_int == _QMT_NAN_HEX or math.isnan(value):
        return None
    return value


def _ts_to_datetime(ts_ms: int) -> Optional[str]:
    """将毫秒级时间戳转为 ISO 格式日期字符串 (北京时间 UTC+8)"""
    if not _is_valid_timestamp(ts_ms):
        return None
    try:
        return pd.to_datetime(ts_ms, unit="ms", utc=True).tz_convert("Asia/Shanghai").strftime("%Y-%m-%d")
    except (ValueError, OSError):
        return None


def _detect_finance_type(file_path: str) -> Optional[str]:
    """从文件名自动检测财务类型 (如 000001_7001.DAT -> 7001)"""
    name = os.path.basename(file_path)
    for type_id in FINANCE_TYPE_MAP:
        if f"_{type_id}." in name:
            return type_id
    return None


def _parse_report_record(
    record_bytes: bytes, type_id: str
) -> Optional[Dict[str, Any]]:
    """
    解析 7001/7002/7003 报表类记录

    结构:
      - 7001: [ReportDate(8)] [AnnounceDate(8)] [Columns(156 * 8)]
      - 7002: [LeadDate(8)] [ReportDate(8)] [AnnounceDate(8)] [Columns(80 * 8)]
      - 7003: [LeadDate(8)] [ReportDate(8)] [AnnounceDate(8)] [Columns(111 * 8)]
    """
    type_info = FINANCE_TYPE_MAP[type_id]
    num_cols = type_info["num_columns"]
    row: Dict[str, Any] = {"type": type_id, "type_name": type_info["name"]}

    if type_id == "7001":
        # 7001: 直接以 ReportDate 开头
        report_ts = struct.unpack("<q", record_bytes[0:8])[0]
        announce_ts = struct.unpack("<q", record_bytes[8:16])[0]
        data_offset = 16
    else:
        # 7002/7003: LeadDate + ReportDate + AnnounceDate
        lead_ts = struct.unpack("<q", record_bytes[0:8])[0]
        report_ts = struct.unpack("<q", record_bytes[8:16])[0]
        announce_ts = struct.unpack("<q", record_bytes[16:24])[0]
        data_offset = 24
        row["lead_date"] = _ts_to_datetime(lead_ts)

    row["report_date"] = _ts_to_datetime(report_ts)
    row["announce_date"] = _ts_to_datetime(announce_ts)

    # 解析数据列
    columns: List[Optional[float]] = []
    for i in range(num_cols):
        offset = data_offset + i * 8
        if offset + 8 <= len(record_bytes):
            val = _read_f64_or_nan(record_bytes[offset : offset + 8])
            columns.append(val)
        else:
            columns.append(None)

    row["columns"] = columns
    return row


def _parse_capital_record(record_bytes: bytes) -> Dict[str, Any]:
    """解析 7004 股本结构记录 (stride=56)"""
    report_ts = struct.unpack("<q", record_bytes[0:8])[0]
    announce_ts = struct.unpack("<q", record_bytes[8:16])[0]
    total_share = _read_f64_or_nan(record_bytes[16:24])
    flow_share = _read_f64_or_nan(record_bytes[24:32])
    restricted = _read_f64_or_nan(record_bytes[32:40])
    free_float = _read_f64_or_nan(record_bytes[40:48])

    return {
        "type": "7004",
        "type_name": "股本结构",
        "report_date": _ts_to_datetime(report_ts),
        "announce_date": _ts_to_datetime(announce_ts),
        "total_share": total_share,
        "flow_share": flow_share,
        "restricted": restricted,
        "free_float_share": free_float,
    }


def _parse_holder_count_record(record_bytes: bytes) -> Dict[str, Any]:
    """解析 7005 股东户数记录 (stride=64)"""
    announce_ts = struct.unpack("<q", record_bytes[0:8])[0]
    report_ts = struct.unpack("<q", record_bytes[8:16])[0]
    total_holders = _read_f64_or_nan(record_bytes[16:24])
    a_holders = _read_f64_or_nan(record_bytes[24:32])
    b_holders = _read_f64_or_nan(record_bytes[32:40])
    h_holders = _read_f64_or_nan(record_bytes[40:48])
    float_holders = _read_f64_or_nan(record_bytes[48:56])
    other_holders = _read_f64_or_nan(record_bytes[56:64])

    return {
        "type": "7005",
        "type_name": "股东户数",
        "report_date": _ts_to_datetime(report_ts),
        "announce_date": _ts_to_datetime(announce_ts),
        "total_holders": total_holders,
        "a_holders": a_holders,
        "b_holders": b_holders,
        "h_holders": h_holders,
        "float_holders": float_holders,
        "other_holders": other_holders,
    }


def _parse_top_holder_record(record_bytes: bytes, type_id: str) -> Dict[str, Any]:
    """解析 7006/7007 十大股东记录 (stride=416)"""
    announce_ts = struct.unpack("<q", record_bytes[0:8])[0]
    report_ts = struct.unpack("<q", record_bytes[8:16])[0]

    # 股东名称: offset 0x10, 192 字节, UTF-8, \0 截断
    name_raw = record_bytes[0x10:0xD0]
    name = name_raw.split(b"\x00")[0].decode("utf-8", errors="replace").strip()

    # 股东类型: offset 0xD8, 56 字节
    holder_type_raw = record_bytes[0xD8:0x110]
    holder_type = holder_type_raw.split(b"\x00")[0].decode("utf-8", errors="replace").strip()

    # 持股数量: offset 0x110
    hold_amount = _read_f64_or_nan(record_bytes[0x110:0x118])

    # 变动原因: offset 0x118, 16 字节
    change_reason_raw = record_bytes[0x118:0x128]
    change_reason = change_reason_raw.split(b"\x00")[0].decode("utf-8", errors="replace").strip()

    # 持股比例: offset 0x130
    hold_ratio = _read_f64_or_nan(record_bytes[0x130:0x138])

    # 股份性质: offset 0x138, 96 字节
    share_type_raw = record_bytes[0x138:0x198]
    share_type = share_type_raw.split(b"\x00")[0].decode("utf-8", errors="replace").strip()

    # 排名: offset 0x19C
    rank = struct.unpack("<I", record_bytes[0x19C:0x1A0])[0]

    type_info = FINANCE_TYPE_MAP[type_id]
    return {
        "type": type_id,
        "type_name": type_info["name"],
        "report_date": _ts_to_datetime(report_ts),
        "announce_date": _ts_to_datetime(announce_ts),
        "name": name,
        "holder_type": holder_type,
        "hold_amount": hold_amount,
        "change_reason": change_reason,
        "hold_ratio": hold_ratio,
        "share_type": share_type,
        "rank": rank,
    }


def _parse_ratios_record(record_bytes: bytes) -> Dict[str, Any]:
    """解析 7008 财务比率记录 (stride=344)"""
    report_ts = struct.unpack("<q", record_bytes[0:8])[0]
    announce_ts = struct.unpack("<q", record_bytes[8:16])[0]

    num_cols = 41
    columns: List[Optional[float]] = []
    for i in range(num_cols):
        offset = 16 + i * 8
        if offset + 8 <= len(record_bytes):
            val = _read_f64_or_nan(record_bytes[offset : offset + 8])
            columns.append(val)
        else:
            columns.append(None)

    return {
        "type": "7008",
        "type_name": "财务比率",
        "report_date": _ts_to_datetime(report_ts),
        "announce_date": _ts_to_datetime(announce_ts),
        "columns": columns,
    }


def parse_finance(file_path: str) -> Optional[pd.DataFrame]:
    """
    解析 QMT 财务数据文件 (.DAT)

    自动识别 7001-7008 类型，按定长步长读取记录。

    Args:
        file_path: 财务数据文件路径

    Returns:
        解析成功返回 DataFrame，失败返回 None
    """
    if not isinstance(file_path, str):
        raise TypeError(f"file_path 必须是字符串类型，当前类型: {type(file_path)}")

    if not file_path.strip():
        raise ValueError("文件路径不能为空")

    if not file_path.lower().endswith(".dat"):
        raise ValueError("文件必须是 .dat 或 .DAT 格式")

    if not os.path.exists(file_path):
        return None

    # 检测财务类型
    type_id = _detect_finance_type(file_path)
    if type_id is None:
        return None

    type_info = FINANCE_TYPE_MAP[type_id]
    stride = type_info["stride"]
    records: List[Dict[str, Any]] = []

    try:
        with open(file_path, "rb") as f:
            while True:
                record_bytes = f.read(stride)
                if not record_bytes or len(record_bytes) < stride:
                    break

                if type_id in ("7001", "7002", "7003"):
                    record = _parse_report_record(record_bytes, type_id)
                elif type_id == "7004":
                    record = _parse_capital_record(record_bytes)
                elif type_id == "7005":
                    record = _parse_holder_count_record(record_bytes)
                elif type_id in ("7006", "7007"):
                    record = _parse_top_holder_record(record_bytes, type_id)
                elif type_id == "7008":
                    record = _parse_ratios_record(record_bytes)
                else:
                    continue

                if record is not None:
                    records.append(record)

    except Exception as e:
        return None

    if not records:
        return pd.DataFrame()

    df = pd.DataFrame(records)

    # 对于报表类 (7001/7002/7003/7008)，将 columns 列展平为独立列
    if "columns" in df.columns:
        # 保留非 columns 列
        meta_cols = [c for c in df.columns if c != "columns"]
        expanded = pd.DataFrame(df["columns"].tolist())
        named = COLUMN_NAMES.get(type_id, [])
        n = len(expanded.columns)
        if len(named) >= n:
            cols = list(named[:n])
        else:
            cols = list(named) + [f"col_{i}" for i in range(len(named), n)]
        # 列名去重：Rust 源含重复列名(如 net_incr_fund_borr_ofi / sales_cash_flow)，
        # 重复的加 _2/_3 后缀。否则 DataFrame 有重复列，row[col] 返回 Series，
        # _paginate_data 的 pd.isna 会报 "truth value of a Series is ambiguous"
        seen: Dict[str, int] = {}
        unique_cols: List[str] = []
        for c in cols:
            if c in seen:
                seen[c] += 1
                unique_cols.append(f"{c}_{seen[c]}")
            else:
                seen[c] = 1
                unique_cols.append(c)
        expanded.columns = unique_cols
        # 丢弃 Rust 占位列 (__extra_N)：QMT 二进制中尚未逆向命名的尾部字段，无业务含义
        keep = [c for c in unique_cols if not c.startswith("__extra_")]
        expanded = expanded[keep]
        df = pd.concat([df[meta_cols].reset_index(drop=True), expanded], axis=1)

    # 按 report_date 降序（最新财报在前），同报告期内按 announce_date 降序（最新修正版在前）
    # 这样 drop_duplicates(keep="first") 即可取每个报告期的最新修正版，用于防未来函数
    if "report_date" in df.columns and not df.empty:
        sort_cols = ["report_date"]
        if "announce_date" in df.columns:
            sort_cols.append("announce_date")
        df = df.sort_values(sort_cols, ascending=False, na_position="last").reset_index(drop=True)

    return df
