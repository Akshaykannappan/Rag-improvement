# Mapping database column names (in lowercase) to canonical business metrics
COLUMN_TO_METRIC = {
    # --- Profit Metrics ---
    "wt_profit_woutads_withexp_withacc": "profit",
    "wt_profit_withads_withexp_withacc": "profit",
    "net_profit_incl_gst": "profit",
    "net_profit_with_gst": "profit",
    "profit": "profit",
    "total_profit": "profit",
    "gross_profit": "profit",

    # --- Revenue / Sales Metrics ---
    "wt_netsales": "revenue",
    "revenue": "revenue",
    "ordertotal": "revenue",
    "profitrevenue": "revenue",
    "w_grosssales": "revenue",
    "w_netsales": "revenue",
    "gross_revenue": "revenue",
    "sales": "revenue",
    "total_sales": "revenue",
    "order_value": "revenue",

    # --- Marketing / Ad Spend Metrics ---
    "wt_ads": "ad_spend",
    "w_ads": "ad_spend",
    "ad_spend": "ad_spend",
    "profitadspend": "ad_spend",
    "tacos": "tacos",

    # --- Cost / Fee Metrics ---
    "cost_of_doing_business": "codb",
    "codb": "codb",
    "storagefees": "storage_fees",
    "costperunit": "cost",
    "profitfees": "mp_fees",
    "profitshippingfees": "shipping_fees",
    "profitreturnprice": "return_costs",
    "mp_fee_rebate": "mp_fee_rebate",
    "othercost": "other_costs",

    # --- Reconciliation / Settlement Metrics ---
    "banksettleamount": "settlement",
    "settlementdetails": "settlement",
    "remittance_amount": "settlement",
    "mreconciliation": "reconciliation",
    "variance": "deductions",
    "deduction_leaks": "deductions",

    # --- Quantity Metrics ---
    "we_grossqty": "units",
    "grossqty": "units",
    "netqty": "units",
    "quantity": "units",
    "units_sold": "units",
    "quantityshipped": "units",
    "returnquantity": "units",

    # --- Churn / Activity Metrics ---
    "churn_rate": "churn_rate",
    "activity_id": "activity",
    "payment_id": "payment",
    "amount": "amount",

    # --- Extra columns observed in log queries ---
    "w_stdcost": "cost",
    "w_accountcharges": "mp_fees",
    "w_settledamount": "settlement",
    "unsettledestimate": "settlement",
    "flipkartdiscount": "mp_fees",
    "gt_charge": "mp_fees",
    "gstdiff_withads_withexp_withacc": "gst_discrepancy",
    "gstdiff_grossprofit": "gst_discrepancy",
    "gsttopay": "gst",
    "gstin_grossprofit": "gst",
    "stdcostexc": "cost",
    "otherfees": "mp_fees",
    "claimexc": "claim",
    "invoiceprice": "revenue",
    "inyourhand": "settlement",
    "creturnunits": "units",
    "rtounits": "units",
    "tcsclaimbackinc": "mp_fee_rebate",
    "tcsclaimbackexc": "mp_fee_rebate",
    "tcsinc": "mp_fees",
    "tcstax": "mp_fees",
    "refundsaleexc": "return_costs",
    "refundsaleinc": "return_costs",
    "stdcostinc": "cost",
    "shippingexc": "shipping_fees",
    "shippinginc": "shipping_fees",
    "claiminc": "claim",
    "mpfeesexc": "mp_fees",
    "mpfeesinc": "mp_fees",
    "breakup_invoice": "revenue",
    "itemprice": "revenue",
    "gateway": "payment",
}

# Mapping database column names and query keywords to canonical dimensions
DIMENSION_KEYWORDS = {
    "channel": "channel",
    "sku": "sku",
    "state": "state",
    "brand": "brand",
    "parent": "parent",
    "parent_id": "parent",
    "customer_name": "customer",
    "orgid": "org",
    "org_id": "org",
    "orderdate": "date",
    "fsorderstatus": "status",
    "orderid": "order_id",
    "isreturnsolved": "return_status",
    "fee_name": "fee_type",
    "type": "type",
    "id": "id",
    "weight": "weight",
    "elem": "elem",
}

# Mapping query keywords to canonical time grains
TIME_GRAIN_KEYWORDS = {
    "day": "daily",
    "daily": "daily",
    "week": "weekly",
    "weekly": "weekly",
    "month": "monthly",
    "monthly": "monthly",
    "quarter": "quarterly",
    "quarterly": "quarterly",
    "year": "yearly",
    "yearly": "yearly",
}
