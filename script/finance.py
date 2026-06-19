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
    "7003": {"name": "现金流表", "stride": 920, "num_columns": 111},
    "7004": {"name": "股本表", "stride": 56, "num_columns": 4},
    "7005": {"name": "股东数", "stride": 64, "num_columns": 6},
    "7006": {"name": "十大流通股东", "stride": 416, "num_columns": 5},
    "7007": {"name": "十大股东", "stride": 416, "num_columns": 5},
    "7008": {"name": "主要指标", "stride": 344, "num_columns": 41},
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

# ============================================================
# 字段中文映射（英文 -> 中文，基于字段名语义 + 通用财务术语翻译）
# 用于前端中文表头；去重列名(如 sales_cash_flow_2)查询时回退到原名
# ============================================================

COLUMN_NAMES_CN: Dict[str, str] = {
    # --- meta (官方: m_anntime=披露日期, m_timetag=截止日期) ---
    "m_anntime": "披露日期", "m_timetag": "截止日期",
    "type": "类型", "type_name": "类型名", "report_date": "报告期", "announce_date": "披露日", "lead_date": "牵头日",
    # --- 资产负债表 Balance (官方 ASHAREBALANCESHEET) ---
    "internal_shoule_recv": "内部应收款", "fixed_capital_clearance": "固定资产清理", "should_pay_money": "应付分保账款",
    "settlement_payment": "结算备付金", "receivable_premium": "应收保费", "accounts_receivable_reinsurance": "应收分保账款",
    "reinsurance_contract_reserve": "应收分保合同准备金", "dividends_payable": "应收股利", "tax_rebate_for_export": "应收出口退税",
    "subsidies_receivable": "应收补贴款", "deposit_receivable": "应收保证金", "apportioned_cost": "待摊费用",
    "profit_and_current_assets_with_deal": "待处理流动资产损益", "current_assets_one_year": "一年内到期的非流动资产",
    "long_term_receivables": "长期应收款", "other_long_term_investments": "其他长期投资",
    "original_value_of_fixed_assets": "固定资产原值", "net_value_of_fixed_assets": "固定资产净值",
    "depreciation_reserves_of_fixed_assets": "固定资产减值准备", "productive_biological_assets": "生产性生物资产",
    "public_welfare_biological_assets": "公益性生物资产", "oil_and_gas_assets": "油气资产", "development_expenditure": "开发支出",
    "right_of_split_share_distribution": "股权分置流通权", "other_non_mobile_assets": "其他非流动资产",
    "handling_fee_and_commission": "应付手续费及佣金", "other_payables": "其他应交款", "margin_payable": "应付保证金",
    "internal_accounts_payable": "内部应付款", "advance_cost": "预提费用", "insurance_contract_reserve": "保险合同准备金",
    "broker_buying_and_selling_securities": "代理买卖证券款", "acting_underwriting_securities": "代理承销证券款",
    "international_ticket_settlement": "国际票证结算", "domestic_ticket_settlement": "国内票证结算", "deferred_income": "递延收益",
    "short_term_bonds_payable": "应付短期债券", "long_term_deferred_income": "长期递延收益",
    "undetermined_investment_losses": "未确定的投资损失", "quasi_distribution_of_cash_dividends": "拟分配现金股利",
    "provisions_not": "预计负债", "cust_bank_dep": "吸收存款及同业存放", "provisions": "预计流动负债", "less_tsy_stk": "减:库存股",
    "cash_equivalents": "货币资金", "loans_to_oth_banks": "拆出资金", "tradable_fin_assets": "交易性金融资产",
    "derivative_fin_assets": "衍生金融资产", "bill_receivable": "应收票据", "account_receivable": "应收账款",
    "advance_payment": "预付款项", "int_rcv": "应收利息", "other_receivable": "其他应收款",
    "red_monetary_cap_for_sale": "买入返售金融资产款", "agency_bus_assets": "以公允价值计量且变动计入当期损益的金融资产",
    "inventories": "存货", "other_current_assets": "其他流动资产", "total_current_assets": "流动资产合计",
    "loans_and_adv_granted": "发放贷款及垫款", "fin_assets_avail_for_sale": "可供出售金融资产",
    "held_to_mty_invest": "持有至到期投资", "long_term_eqy_invest": "长期股权投资", "invest_real_estate": "投资性房地产",
    "accumulated_depreciation": "累计折旧", "fix_assets": "固定资产", "constru_in_process": "在建工程",
    "construction_materials": "工程物资", "long_term_liabilities": "长期负债", "intang_assets": "无形资产",
    "goodwill": "商誉", "long_deferred_expense": "长期待摊费用", "deferred_tax_assets": "递延所得税资产",
    "total_non_current_assets": "非流动资产合计", "tot_assets": "资产总计", "shortterm_loan": "短期借款",
    "borrow_central_bank": "向中央银行借款", "loans_oth_banks": "拆入资金", "tradable_fin_liab": "交易性金融负债",
    "derivative_fin_liab": "衍生金融负债", "notes_payable": "应付票据", "accounts_payable": "应付账款",
    "advance_peceipts": "预收账款", "fund_sales_fin_assets_rp": "卖出回购金融资产款", "empl_ben_payable": "应付职工薪酬",
    "taxes_surcharges_payable": "应交税费", "int_payable": "应付利息", "dividend_payable": "应付股利",
    "other_payable": "其他应付款", "non_current_liability_in_one_year": "一年内到期的非流动负债",
    "other_current_liability": "其他流动负债", "total_current_liability": "流动负债合计", "long_term_loans": "长期借款",
    "bonds_payable": "应付债券", "longterm_account_payable": "长期应付款", "grants_received": "专项应付款",
    "deferred_tax_liab": "递延所得税负债", "other_non_current_liabilities": "其他非流动负债",
    "non_current_liabilities": "非流动负债合计", "tot_liab": "负债合计", "cap_stk": "实收资本(或股本)",
    "cap_rsrv": "资本公积", "specific_reserves": "专项储备", "surplus_rsrv": "盈余公积", "prov_nom_risks": "一般风险准备",
    "undistributed_profit": "未分配利润", "cnvd_diff_foreign_curr_stat": "外币报表折算差额",
    "tot_shrhldr_eqy_excl_min_int": "归属于母公司股东权益合计", "minority_int": "少数股东权益",
    "total_equity": "所有者权益合计", "tot_liab_shrhldr_eqy": "负债和股东权益总计",
    # --- 利润表 Income (官方 ASHAREINCOME) ---
    "revenue_inc": "营业收入", "earned_premium": "已赚保费", "real_estate_sales_income": "房地产销售收入",
    "total_operating_cost": "营业总成本", "real_estate_sales_cost": "房地产销售成本", "research_expenses": "研发费用",
    "surrender_value": "退保金", "net_payments": "赔付支出净额", "net_withdrawal_ins_con_res": "提取保险合同准备金净额",
    "policy_dividend_expenses": "保单红利支出", "reinsurance_cost": "分保费用", "change_income_fair_value": "公允价值变动收益",
    "futures_loss": "期货损益", "trust_income": "托管收益", "subsidize_revenue": "补贴收入",
    "other_business_profits": "其他业务利润", "net_profit_excl_merged_int_inc": "被合并方在合并前实现净利润",
    "int_inc": "利息收入", "handling_chrg_comm_inc": "手续费及佣金收入", "less_handling_chrg_comm_exp": "手续费及佣金支出",
    "other_bus_cost": "其他业务成本", "plus_net_gain_fx_trans": "汇兑收益", "il_net_loss_disp_noncur_asset": "非流动资产处置收益",
    "inc_tax": "所得税费用", "unconfirmed_invest_loss": "未确认投资损失",
    "net_profit_excl_min_int_inc": "归属于母公司所有者的净利润", "less_int_exp": "利息支出", "other_bus_inc": "其他业务收入",
    "revenue": "营业总收入", "total_expense": "营业成本", "less_taxes_surcharges_ops": "营业税金及附加",
    "sale_expense": "销售费用", "less_gerl_admin_exp": "管理费用", "financial_expense": "财务费用",
    "less_impair_loss_assets": "资产减值损失", "plus_net_invest_inc": "投资收益",
    "incl_inc_invest_assoc_jv_entp": "联营企业和合营企业的投资收益", "oper_profit": "营业利润",
    "plus_non_oper_rev": "营业外收入", "less_non_oper_exp": "营业外支出", "tot_profit": "利润总额",
    "net_profit_incl_min_int_inc": "净利润", "net_profit_incl_min_int_inc_after": "净利润(扣除非经常性损益后)",
    "minority_int_inc": "少数股东损益", "s_fa_eps_basic": "基本每股收益", "s_fa_eps_diluted": "稀释每股收益",
    "total_income": "综合收益总额", "total_income_minority": "归属于少数股东的综合收益总额", "other_compreh_inc": "其他收益",
    # --- 现金流表 CashFlow (官方 ASHARECASHFLOW) ---
    "cash_received_ori_ins_contract_pre": "收到原保险合同保费取得的现金", "net_cash_received_rei_ope": "收到再保险业务现金净额",
    "net_increase_insured_funds": "保户储金及投资款净增加额", "net_increase_in_disposal": "处置交易性金融资产净增加额",
    "cash_for_interest": "收取利息手续费及佣金的现金", "net_increase_in_repurchase_funds": "回购业务资金净增加额",
    "cash_for_payment_original_insurance": "支付原保险合同赔付款项的现金", "cash_payment_policy_dividends": "支付保单红利的现金",
    "disposal_other_business_units": "处置子公司及其他收到的现金", "cash_received_from_pledges": "减少质押和定期存款所收到的现金",
    "cash_paid_for_investments": "投资所支付的现金", "net_increase_in_pledged_loans": "质押贷款净增加额",
    "cash_paid_by_subsidiaries": "取得子公司及其他营业单位支付的现金净额", "increase_in_cash_paid": "增加质押和定期存款所支付的现金",
    "cass_received_sub_abs": "其中子公司吸收现金", "cass_received_sub_investments": "其中子公司支付给少数股东的股利润",
    "minority_shareholder_profit_loss": "少数股东损益", "unrecognized_investment_losses": "未确认的投资损失",
    "ncrease_deferred_income": "递延收益增加(减减少)", "projected_liability": "预计负债",
    "increase_operational_payables": "经营性应付项目的增加", "reduction_outstanding_amounts_less": "已完工尚未结算款的减少(减增加)",
    "reduction_outstanding_amounts_more": "已结算尚未完工款的增加(减减少)", "goods_sale_and_service_render_cash": "销售商品提供劳务收到的现金",
    "net_incr_dep_cob": "客户存款和同业存放款项净增加额", "net_incr_loans_central_bank": "向中央银行借款净增加额",
    "net_incr_fund_borr_ofi": "向其他金融机构拆入资金净增加额", "tax_levy_refund": "收到的税费与返还",
    "cash_paid_invest": "投资支付的现金", "other_cash_recp_ral_oper_act": "收到的其他与经营活动有关的现金",
    "stot_cash_inflows_oper_act": "经营活动现金流入小计", "goods_and_services_cash_paid": "购买商品接受劳务支付的现金",
    "net_incr_clients_loan_adv": "客户贷款及垫款净增加额", "net_incr_dep_cbob": "存放中央银行和同业款项净增加额",
    "handling_chrg_paid": "支付利息手续费及佣金的现金", "cash_pay_beh_empl": "支付给职工以及为职工支付的现金",
    "pay_all_typ_tax": "支付的各项税费", "other_cash_pay_ral_oper_act": "支付其他与经营活动有关的现金",
    "stot_cash_outflows_oper_act": "经营活动现金流出小计", "net_cash_flows_oper_act": "经营活动产生的现金流量净额",
    "cash_recp_disp_withdrwl_invest": "收回投资所收到的现金", "cash_recp_return_invest": "取得投资收益所收到的现金",
    "net_cash_recp_disp_fiolta": "处置固定资产无形资产和其他长期投资收到的现金", "other_cash_recp_ral_inv_act": "收到的其他与投资活动有关的现金",
    "stot_cash_inflows_inv_act": "投资活动现金流入小计", "cash_pay_acq_const_fiolta": "购建固定资产无形资产和其他长期投资支付的现金",
    "stot_cash_outflows_inv_act": "投资活动现金流出小计", "net_cash_flows_inv_act": "投资活动产生的现金流量净额",
    "cash_recp_cap_contrib": "吸收投资收到的现金", "cash_recp_borrow": "取得借款收到的现金",
    "proc_issue_bonds": "发行债券收到的现金", "other_cash_recp_ral_fnc_act": "收到其他与筹资活动有关的现金",
    "stot_cash_inflows_fnc_act": "筹资活动现金流入小计", "cash_prepay_amt_borr": "偿还债务支付现金",
    "cash_pay_dist_dpcp_int_exp": "分配股利利润或偿付利息支付的现金", "other_cash_pay_ral_fnc_act": "支付其他与筹资的现金",
    "stot_cash_outflows_fnc_act": "筹资活动现金流出小计", "net_cash_flows_fnc_act": "筹资活动产生的现金流量净额",
    "eff_fx_flu_cash": "汇率变动对现金的影响", "net_incr_cash_cash_equ": "现金及现金等价物净增加额",
    "cash_cash_equ_beg_period": "期初现金及现金等价物余额", "cash_cash_equ_end_period": "期末现金及现金等价物余额",
    "net_profit": "净利润", "plus_prov_depr_assets": "资产减值准备", "depr_fa_coga_dpba": "固定资产折旧油气资产折耗生产性物资折旧",
    "amort_intang_assets": "无形资产摊销", "amort_lt_deferred_exp": "长期待摊费用摊销", "decr_deferred_exp": "待摊费用的减少",
    "incr_acc_exp": "预提费用的增加", "loss_disp_fiolta": "处置固定资产无形资产和其他长期资产的损失",
    "loss_scr_fa": "固定资产报废损失", "loss_fv_chg": "公允价值变动损失", "fin_exp": "财务费用", "invest_loss": "投资损失",
    "decr_deferred_inc_tax_assets": "递延所得税资产减少", "incr_deferred_inc_tax_liab": "递延所得税负债增加",
    "decr_inventories": "存货的减少", "decr_oper_payable": "经营性应收项目的减少", "others": "其他",
    "im_net_cash_flows_oper_act": "经营活动产生现金流量净额", "conv_debt_into_cap": "债务转为资本",
    "conv_corp_bonds_due_within_1y": "一年内到期的可转换公司债券", "fa_fnc_leases": "融资租入固定资产",
    "end_bal_cash": "现金的期末余额", "less_beg_bal_cash": "现金的期初余额", "plus_end_bal_cash_equ": "现金等价物的期末余额",
    "less_beg_bal_cash_equ": "现金等价物的期初余额", "im_net_incr_cash_cash_equ": "现金及现金等价物的净增加额",
    # --- 主要指标 PershareIndex (官方 PERSHAREINDEX) ---
    "s_fa_ocfps": "每股经营活动现金流量", "s_fa_bps": "每股净资产", "s_fa_undistributedps": "每股未分配利润",
    "s_fa_surpluscapitalps": "每股资本公积金", "adjusted_earnings_per_share": "扣非每股收益", "du_return_on_equity": "净资产收益率",
    "sales_gross_profit": "销售毛利率", "inc_revenue_rate": "主营收入同比增长", "du_profit_rate": "净利润同比增长",
    "inc_net_profit_rate": "归属于母公司所有者的净利润同比增长", "adjusted_net_profit_rate": "扣非净利润同比增长",
    "inc_total_revenue_annual": "营业总收入滚动环比增长", "inc_net_profit_to_shareholders_annual": "归属净利润滚动环比增长",
    "adjusted_profit_to_profit_annual": "扣非净利润滚动环比增长", "equity_roe": "加权净资产收益率",
    "net_roe": "摊薄净资产收益率", "total_roe": "摊薄总资产收益率", "gross_profit": "毛利率",
    "actual_tax_rate": "实际税率", "pre_pay_operate_income": "预收款营业收入", "sales_cash_flow": "销售现金流营业收入",
    "gear_ratio": "资产负债比率", "inventory_turnover": "存货周转率", "inc_revenue": "营业收入同比增长",
    "inc_gross_profit": "毛利润同比增长", "inc_profit_before_tax": "利润总额同比增长", "du_profit": "杜邦利润",
    "inc_net_profit": "净利润同比增长", "adjusted_net_profit": "调整后净利润",
    # --- 官方表未列的补充字段 (m_ 银行/保险扩展字段 + 少数报表字段，语义翻译) ---
    "inventory_depreciation_reserve": "存货跌价准备", "current_ratio": "流动比率",
    "operating_revenue": "营业收入", "cost_of_goods_sold": "营业成本",
    "m_cashAdepositsCentralBank": "现金及存放中央银行款项", "m_nobleMetal": "贵金属",
    "m_depositsOtherFinancialInstitutions": "存放同业款项", "m_currentInvestment": "交易性金融资产",
    "m_redemptoryMonetaryCapitalSale": "卖出回购金融资产款", "m_netAmountSubrogation": "代位追偿款净额",
    "m_refundableDeposits": "应退存款", "m_netAmountLoanPledged": "质押贷款净额", "m_fixedTimeDeposit": "定期存款",
    "m_netLongtermDebtInvestments": "长期债权投资净额", "m_permanentInvestment": "永久投资",
    "m_depositForcapitalRecognizance": "资本性保证金存款", "m_netBalConstructionProgress": "在建工程净额",
    "m_separateAccountAssets": "独立账户资产", "m_capitalInvicariousBussiness": "代客理财资本",
    "m_otherAssets": "其他资产", "m_depositsWithBanksOtherFinancialIns": "存放银行及同业款项",
    "m_indemnityPayable": "应付赔款", "m_policyDividendPayable": "应付保单红利",
    "m_guaranteeInvestmentFunds": "担保投资基金", "m_premiumsReceivedAdvance": "预收保费",
    "m_insuranceLiabilities": "保险负债", "m_liabilitiesIndependentAccounts": "独立账户负债",
    "m_liabilitiesVicariousBusiness": "代客理财负债", "m_otherLiablities": "其他负债",
    "m_capitalPremium": "资本溢价", "m_petainedProfit": "留存收益",
    "m_provisionTransactionRisk": "交易风险准备", "m_otherReserves": "其他储备",
    "m_netinterestIncome": "净利息收入", "m_netFeesCommissions": "净手续费及佣金收入",
    "m_insuranceBusiness": "保险业务收入", "m_separatePremium": "分出保费",
    "m_asideReservesUndueLiabilities": "提取未到期责任准备金", "m_paymentsInsuranceClaims": "赔付支出",
    "m_amortizedCompensationExpenses": "摊回赔付支出", "m_netReserveInsuranceLiability": "保险责任准备金净额",
    "m_policyReserve": "保单责任准备金", "m_amortizeInsuranceReserve": "摊回保险责任准备金",
    "m_nsuranceFeesCommissionExpenses": "手续费及佣金支出", "m_operationAdministrativeExpense": "业务及管理费",
    "m_amortizedReinsuranceExpenditure": "摊回分保费用", "m_netProfitLossdisposalNonassets": "资产处置损益",
    "m_otherItemsAffectingNetProfit": "其他影响净利润项目",
    "net_cash_deal_subcompany": "子公司现金交易净额", "fix_intan_other_asset_dispo_cash_payment": "购建固定无形其他资产支付的现金",
    "cash_from_mino_s_invest_sub": "子公司少数股东投资的现金", "other_cash_pay_ral_inv_act": "投资活动其他现金支付",
    "m_netDecreaseUnwindingFunds": "减:解付资金净额", "m_netReductionPurchaseRebates": "减:回购支出净额",
    "m_netIncreaseDepositsBanks": "存款银行净增加额", "m_netCashReinsuranceBusiness": "再保险业务现金净额",
    "m_netReductionDeposInveFunds": "减:存款投资基金净额", "m_netIncreaseUnwindingFunds": "解付资金净增加额",
    "m_netReductionAmountBorrowedFunds": "减:借入资金净额", "m_netReductionSaleRepurchaseProceeds": "减:卖出回购款净额",
    "m_paymentOtherCashRelated": "其他相关现金支付", "m_cashOutFlowsInvesactivities": "投资活动现金流出",
    "m_absorbCashEquityInv": "吸收现金权益投资", "m_otherImpactsOnCash": "其他现金影响",
    "m_addOperatingReceivableItems": "加:经营性应收项目",
    # --- 7004 股本表 / 7005 股东数 / 7006-7007 十大股东 ---
    # (parser 自定义字段名，与官方 API 字段名 total_capital/quantity 等不同)
    "total_share": "总股本", "flow_share": "流通股本", "restricted": "限售股本", "free_float_share": "自由流通股本",
    "total_holders": "股东总数", "a_holders": "A股股东户数", "b_holders": "B股股东户数",
    "h_holders": "H股股东户数", "float_holders": "已流通股东户数", "other_holders": "未流通股东户数",
    "name": "股东名称", "holder_type": "股东类型", "hold_amount": "持股数量",
    "change_reason": "变动原因", "hold_ratio": "持股比例", "share_type": "股份性质", "rank": "持股排名",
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
