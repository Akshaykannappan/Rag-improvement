import re
from config import RAW_CHAT_LOG, CLEANED_QUERIES_PATH, MIN_QUERY_LENGTH
from utils import load_chat_log, write_jsonl

# Expanded D2C marketplace, logistics, payment, and finance keywords
ECOMMERCE_KEYWORDS = {
    # Finance & Metrics
    'profit', 'loss', 'sale', 'sales', 'revenue', 'cost', 'spend', 'ads', 'ad', 
    'tacos', 'acos', 'mrp', 'sku', 'skuwise', 'channel', 'order', 'orders', 
    'return', 'returns', 'deadstock', 'dead_stock', 'inventory', 'settlement', 
    'reconciliation', 'report', 'analysis', 'metrics', 'charge', 'charges', 
    'fees', 'fee', 'gst', 'diagnostic', 'gross', 'net', 'margin', 'margins', 
    'discount', 'discounts', 'payment', 'payments', 'qty', 'quantity', 'shipped', 
    'delivered', 'rto', 'rto_value', 'rto_qty', 'cod', 'prepaid', 'payout', 
    'ledger', 'audit', 'billing', 'invoice', 'invoices', 'tax', 'taxes', 'refund',
    'refunds', 'value', 'unsettled', 'overcharge', 'overcharges', 'recovery',
    
    # E-Commerce & Marketplace Integrations (40+ Channels)
    'amazon', 'shopify', 'flipkart', 'myntra', 'meesho', 'ajio', 'nykaa', 
    'blinkit', 'zepto', 'instamart', 'bigbasket', 'swiggy', 'zomato', 'dunzo', 
    'jiomart', 'woolworths', 'quickcommerce', 'woocommerce', 'magento', 
    'salesforce', 'bigcommerce', 'tata', 'cliq', 'tatacliq', 'purple', 'limeroad',
    
    # Logistics & Shipping Integrations
    'bluedart', 'delhivery', 'shiprocket', 'xpressbees', 'shadowfax', 'dtdc', 
    'ekart', 'fedex', 'dhl', 'tracking', 'courier', 'shipping', 'manifest',
    
    # Payment Gateways & FinTech Integrations
    'razorpay', 'paytm', 'stripe', 'paypal', 'phonepe', 'cashfree', 'simpl', 
    'cred', 'gateway', 'escrow', 'transaction', 'transactions',
    
    # Database / System Entities
    'orgid', 'org_id', 'fs_skuwise_ordertable', 'fs_skuwise', 'ordertable'
}

# Phrases that indicate a pure formatting request, not a new question
FORMATTING_PHRASES = [
    "table format", "share the above", "in a table",
]


def is_formatting_request(message: str) -> bool:
    if len(message) >= 60:
        return False
    lower = message.lower()
    return any(phrase in lower for phrase in FORMATTING_PHRASES)


def is_noise(message: str) -> bool:
    if not message or not message.strip():
        return True
    
    clean_msg = message.strip().lower()
    
    # Keep standard tag triggers (e.g. @analysis, @marketing) as D2C clients use them as report triggers
    if clean_msg.startswith('@'):
        return False
        
    # Extract words
    words = set(re.findall(r"\b\w+\b", clean_msg))
    
    # Check if the query targets D2C domain keywords
    has_ecommerce_keyword = bool(words.intersection(ECOMMERCE_KEYWORDS))
    
    # If the query is short and has no domain keywords, it is conversational noise (e.g. "hey", "yes please")
    if len(message) < MIN_QUERY_LENGTH and not has_ecommerce_keyword:
        return True
        
    if is_formatting_request(message):
        return True
        
    return False


def clean_and_filter():
    rows = load_chat_log(RAW_CHAT_LOG)
    user_rows = [r for r in rows if r.get('role') == 'user']

    kept = []
    dropped_count = 0

    for row in user_rows:
        message = row.get('message', '')
        if is_noise(message):
            dropped_count += 1
            continue
        kept.append({
            'message': message.strip(),
            'created_at': row.get('created_at'),
        })

    write_jsonl(CLEANED_QUERIES_PATH, kept)

    print(f"Total user messages: {len(user_rows)}")
    print(f"Dropped as noise: {dropped_count}")
    print(f"Kept as candidates: {len(kept)}")


if __name__ == '__main__':
    clean_and_filter()