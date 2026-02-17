
from app import db
from app.models import MenuItem, Order, OrderItem
from app.rag.retrieve import query_vector_store
from datetime import datetime
from flask import session
import json
import os

# Shop address configuration
SHOP_ADDRESS = os.environ.get('SHOP_ADDRESS', '123 Main Street, Lahore, Pakistan')
MAX_DELIVERY_DISTANCE_KM = 20

def calculate_distance(address1, address2):
    """Calculate distance between two addresses using geopy."""
    try:
        from geopy.geocoders import Nominatim
        from geopy.distance import geodesic
        import time
        
        geolocator = Nominatim(user_agent="restaurant_delivery", timeout=10)
        
        # Retry logic for geocoding
        max_retries = 3
        for attempt in range(max_retries):
            try:
                location1 = geolocator.geocode(address1)
                location2 = geolocator.geocode(address2)
                break
            except Exception as e:
                if attempt < max_retries - 1:
                    time.sleep(2)
                    continue
                else:
                    raise e
        
        if not location1 or not location2:
            return None
        
        coords1 = (location1.latitude, location1.longitude)
        coords2 = (location2.latitude, location2.longitude)
        
        distance = geodesic(coords1, coords2).kilometers
        return distance
    except Exception as e:
        print(f"Distance calculation error: {e}")
        return None

def validate_delivery_address(customer_address):
    """Validate if customer address is within delivery range."""
    distance = calculate_distance(SHOP_ADDRESS, customer_address)
    
    if distance is None:
        # If we can't calculate distance, reject the order
        print(f"ERROR: Could not calculate distance for address: {customer_address}")
        return False, "Sorry, we could not verify your address. Please provide a complete and valid address."
    
    if distance > MAX_DELIVERY_DISTANCE_KM:
        return False, f"Sorry, your address is {distance:.1f} km away. We only deliver within {MAX_DELIVERY_DISTANCE_KM} km radius."
    
    return True, f"Address verified ({distance:.1f} km from shop)"

def get_conversation_state():
    """Get conversation state from Flask session."""
    if 'conversation_state' not in session:
        session['conversation_state'] = {
            'pending_db_action': None,
            'pending_order_verification': None,
            'user_confirmed_db': False,
            'verified_order_access': False,
            'current_order': {
                'customer_name': None,
                'phone_number': None,
                'address': None,
                'items_with_quantities': [],
                'payment_method': None
            },
            'order_in_progress': False
        }
    return session['conversation_state']

def save_conversation_state(state):
    """Save conversation state to Flask session."""
    session['conversation_state'] = state
    session.permanent = True

def reset_order_state():
    """Reset the current order state."""
    state = get_conversation_state()
    state['current_order'] = {
        'customer_name': None,
        'phone_number': None,
        'address': None,
        'items_with_quantities': [],
        'payment_method': None
    }
    state['order_in_progress'] = False
    save_conversation_state(state)

def update_order_field(field, value):
    """Update a specific field in the current order."""
    state = get_conversation_state()
    if field in state['current_order']:
        # For items field, allow re-setting if it's empty (after failed attempt)
        if field == 'items_with_quantities' and state['current_order'][field]:
            print(f"DEBUG - Items already set, skipping update")
            return False
        # Normalize items list to ensure correct format
        if field == 'items_with_quantities' and isinstance(value, list):
            value = normalize_items_list(value)
        state['current_order'][field] = value
        print(f"DEBUG - Updated {field}: {value}")
        save_conversation_state(state)
        return True
    return False

def get_missing_fields():
    """Get list of missing required fields."""
    state = get_conversation_state()
    order = state['current_order']
    missing = []
    
    if not order['customer_name']:
        missing.append('customer name')
    if not order['phone_number']:
        missing.append('phone number')
    if not order['address']:
        missing.append('address')
    if not order['items_with_quantities']:
        missing.append('items with quantities')
    # Payment method defaults to COD, so don't check for it
    
    return missing

def parse_phone_number(phone_text):
    """Convert phone number from text to digits."""
    import re
    
    # Word to digit mapping
    word_to_digit = {
        'zero': '0', 'one': '1', 'two': '2', 'three': '3', 'four': '4',
        'five': '5', 'six': '6', 'seven': '7', 'eight': '8', 'nine': '9'
    }
    
    # First try to extract existing digits (handles "0 3 4 5 1 2 3 4 5 6")
    digits = re.findall(r'\d', phone_text)
    if len(digits) >= 10:
        phone_number = ''.join(digits)
        print(f"DEBUG - Extracted phone digits: '{phone_number}'")
        return phone_number
    
    # Convert words to digits
    words = phone_text.lower().split()
    phone_digits = ''
    for word in words:
        if word in word_to_digit:
            phone_digits += word_to_digit[word]
    
    if len(phone_digits) >= 10:
        print(f"DEBUG - Converted phone words to digits: '{phone_digits}'")
        return phone_digits
    
    return phone_text

def parse_items_with_quantities(text):
    """Parse items and quantities from text."""
    import re
    
    # Number word mapping
    word_to_num = {
        'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5,
        'six': 6, 'seven': 7, 'eight': 8, 'nine': 9, 'ten': 10
    }
    
    items = []
    
    # Split on 'and' first, then extract qty + item from each part
    # This prevents 'and' from being captured as part of an item name
    parts = re.split(r'\band\b', text, flags=re.IGNORECASE)
    
    pattern = r'(\d+|one|two|three|four|five|six|seven|eight|nine|ten)\s+(mint\s+margarita|ice\s+cream|chese\s+bugger|[a-zA-Z]+)'  
    
    for part in parts:
        matches = re.findall(pattern, part.strip(), re.IGNORECASE)
        
        for match in matches:
            qty_str, item_name = match
            
            # Convert quantity
            if qty_str.isdigit():
                qty = int(qty_str)
            else:
                qty = word_to_num.get(qty_str.lower(), 1)
            
            item_name = item_name.strip()
            # Filter out common non-food words
            non_food_words = ['address', 'phone', 'number', 'street', 'wanted', 'then', 'please', 'also', 'with']
            if (item_name and len(item_name) > 2 and 
                item_name.lower() not in non_food_words and
                len(item_name) < 50):
                items.append([item_name, qty])
                print(f"DEBUG - Parsed item: '{item_name}' quantity: {qty}")
    
    return items

def validate_payment_method(text):
    """Validate and normalize payment method."""
    text_lower = text.lower()
    if 'cod' in text_lower or 'cash' in text_lower:
        return 'COD'
    elif 'online' in text_lower or 'card' in text_lower or 'digital' in text_lower:
        return 'Online'
    return None

def normalize_items_list(items):
    """Normalize items to ensure format is always [[str, int], ...].
    Handles extra nesting, non-string names, and non-int quantities."""
    if not items:
        return []
    
    # Handle extra nesting: [[[str, int], ...]] -> [[str, int], ...]
    if (len(items) == 1 and isinstance(items[0], (list, tuple)) 
        and len(items[0]) > 0 and isinstance(items[0][0], (list, tuple))):
        items = items[0]
    
    normalized = []
    for item in items:
        if isinstance(item, (list, tuple)) and len(item) >= 2:
            name = item[0]
            qty = item[1]
            
            # If name is itself a list/tuple, extract the first string element
            if isinstance(name, (list, tuple)):
                name = str(name[0]) if name else ""
            else:
                name = str(name)
            
            # Ensure qty is int
            try:
                qty = int(qty)
            except (ValueError, TypeError):
                qty = 1
            
            name = name.strip()
            if name and len(name) > 1:
                normalized.append([name, qty])
    
    return normalized

def lookup_menu(query=None, category=None):
    """
    READ-ONLY: Searches the menu for items matching the query or category.
    """
    if category:
        items = MenuItem.query.filter(MenuItem.category.ilike(f'%{category}%')).all()
    elif query and not any(word in query.lower() for word in ['menu', 'items', 'all', 'show', 'tell']):
        # Specific item search
        items = MenuItem.query.filter(MenuItem.name.ilike(f'%{query}%')).all()
    else:
        # Show all menu items
        items = MenuItem.query.all()
    
    if not items:
        return "No menu items found matching that description."
    
    # Group items by category for better display
    categories = {}
    for item in items:
        if item.category not in categories:
            categories[item.category] = []
        categories[item.category].append(item)
    
    result = "Here are our menu items:\n\n"
    for cat, cat_items in categories.items():
        result += f"{cat.upper()}\n"
        for item in cat_items:
            result += f"• {item.name} - {item.price} PKR\n"
        result += "\n"
    
    return result.strip()

def get_menu_item_by_name(name):
    """
    READ-ONLY: Get specific menu item by name.
    """
    item = MenuItem.query.filter(MenuItem.name.ilike(f'%{name}%')).first()
    if not item:
        return f"Menu item '{name}' not found."
    return f"{item.name}: ${item.price} - {item.description} [Category: {item.category}]"

def _items_match(user_item, db_item):
    """Check if user item matches database item with fuzzy logic."""
    from difflib import SequenceMatcher
    
    user_lower = user_item.lower().strip()
    db_lower = db_item.lower().strip()
    
    # Direct match
    if user_lower == db_lower:
        return True
    
    # Remove plural 's' for comparison
    user_singular = user_lower[:-1] if user_lower.endswith('s') else user_lower
    db_singular = db_lower[:-1] if db_lower.endswith('s') else db_lower
    
    # Substring / partial match
    if len(user_singular) > 3 and len(db_singular) > 3:
        if user_singular in db_singular or db_singular in user_singular:
            return True
    
    # Fuzzy match using SequenceMatcher (threshold 0.6)
    ratio = SequenceMatcher(None, user_lower, db_lower).ratio()
    if ratio >= 0.6:
        return True
    
    # Also check singular forms for fuzzy
    if user_singular != user_lower or db_singular != db_lower:
        ratio2 = SequenceMatcher(None, user_singular, db_singular).ratio()
        if ratio2 >= 0.6:
            return True
    
    # Word-level prefix matching: check if user input matches the start of any word in db_item
    if len(user_lower) >= 4:
        for word in db_lower.split():
            if word.startswith(user_lower[:4]) or user_lower.startswith(word[:4]):
                return True
    
    # Known variations mapping (db_item_name_lower -> list of known user misspellings)
    variations = {
        'mint margarita': ['margarita', 'margherita', 'marghrita', 'margaritha', 'margrita', 'mint margherita'],
        'chese bugger': ['cheeseburger', 'cheese burger', 'chese burger', 'burger', 'bugger', 'cheez burger'],
        'pizza': ['piza', 'pizzas', 'pezza'],
        'samosa': ['samosay', 'samose', 'samosas', 'somosa'],
        'ice cream': ['icecream', 'ice-cream', 'icecrem', 'ice crem'],
    }
    
    # Check both directions
    for canonical, misspellings in variations.items():
        # User typed a known misspelling, db_item is the canonical form
        if user_lower in misspellings and db_lower == canonical:
            return True
        if user_singular in misspellings and db_lower == canonical:
            return True
        # User typed the canonical form, db_item is actually stored differently
        if user_lower == canonical and db_lower in misspellings:
            return True
        # Both could be misspellings of the same item
        if user_lower in misspellings and db_lower in misspellings:
            return True
        # User typed a misspelling that's a substring of canonical
        for ms in misspellings:
            if user_lower == ms and canonical in db_lower:
                return True
    
    return False

def create_order(name, phone, address, items_with_quantity):
    """
    Creates a new order. Requires all fields to be provided.
    """
    # Validate required fields
    if not name or not phone or not address or not items_with_quantity:
        missing = []
        if not name: missing.append("customer name")
        if not phone: missing.append("phone number")
        if not address: missing.append("address")
        if not items_with_quantity: missing.append("list of items")
        return f"Missing required information: {', '.join(missing)}. Please provide all details to create the order."
    
    try:
        total_price = 0
        order_items = []
        
        for item_name, quantity in items_with_quantity:
            # Try exact match first
            menu_item = MenuItem.query.filter(MenuItem.name.ilike(f'{item_name}')).first()
            
            # If not found, try singular form (remove 's' from end)
            if not menu_item and item_name.lower().endswith('s'):
                singular_name = item_name[:-1]
                menu_item = MenuItem.query.filter(MenuItem.name.ilike(f'{singular_name}')).first()
            
            # If still not found, try partial match
            if not menu_item:
                menu_item = MenuItem.query.filter(MenuItem.name.ilike(f'%{item_name}%')).first()
            
            if not menu_item:
                # Get available menu items to suggest
                available_items = MenuItem.query.filter(MenuItem.is_available == True).all()
                if available_items:
                    item_names = [item.name for item in available_items[:5]]  # Show first 5
                    return f"Sorry, '{item_name}' is not available on our menu. Available items include: {', '.join(item_names)}. Would you like to order any of these instead?"
                else:
                    return "Sorry, no menu items are currently available. Please contact the restaurant."
            
            if not menu_item.is_available:
                return f"Sorry, '{item_name}' is currently unavailable."
            
            price = menu_item.price * quantity
            total_price += price
            
            order_item = OrderItem(
                menu_item_id=menu_item.id,
                quantity=quantity,
                price_at_time=menu_item.price
            )
            order_items.append(order_item)
            
        order = Order(
            name=name,
            phone=phone,
            address=address,
            total_price=total_price,
            status='Placed',
            created_at=datetime.now()
        )
        
        db.session.add(order)
        db.session.flush() # Get ID
        
        for item in order_items:
            item.order_id = order.id
            db.session.add(item)
            
        db.session.commit()
        return f"Order placed successfully! Order ID: {order.id}. Total: {total_price:.2f} PKR. Please save your order number for future reference."
        
    except Exception as e:
        db.session.rollback()
        return f"Failed to place order: {str(e)}"

def process_conversational_order():
    """Process the current conversational order state."""
    state = get_conversation_state()
    order = state['current_order']
    
    # Check if all fields are filled
    missing = get_missing_fields()
    if missing:
        return f"Still missing: {', '.join(missing)}. Please provide these details."
    
    # Default payment method to COD if not set
    if not order['payment_method']:
        order['payment_method'] = 'COD'
    
    # Save order data (do NOT reset state yet — only reset on success)
    order_data = {
        'name': order['customer_name'],
        'phone': order['phone_number'],
        'address': order['address'],
        'items': order['items_with_quantities'],
        'payment': order['payment_method']
    }
    
    # Create the order with saved data
    result = create_order_with_payment(
        order_data['name'],
        order_data['phone'], 
        order_data['address'],
        order_data['items'],
        order_data['payment']
    )
    
    # Only reset state if order was successful (contains "successfully")
    if 'successfully' in result:
        reset_order_state()
    
    return result

def create_order_with_payment(name, phone, address, items_with_quantity, payment_method):
    """
    Creates a new order with payment method. Used by smart order creation.
    """
    # Validate required fields
    if not name or not phone or not address or not items_with_quantity or not payment_method:
        missing = []
        if not name: missing.append("customer name")
        if not phone: missing.append("phone number")
        if not address: missing.append("address")
        if not items_with_quantity: missing.append("list of items")
        if not payment_method: missing.append("payment method")
        return f"Missing required information: {', '.join(missing)}. Please provide all details to create the order."
    
    try:
        total_price = 0
        order_items = []
        unavailable_items = []
        
        # Normalize items list to prevent type errors from malformed LLM output
        items_with_quantity = normalize_items_list(items_with_quantity)
        
        if not items_with_quantity:
            return "No valid items found for your order. Please try again."
        
        for item_name, quantity in items_with_quantity:
            # Try exact match first
            menu_item = MenuItem.query.filter(MenuItem.name.ilike(f'{item_name}')).first()
            
            # If not found, try singular form (remove 's' from end)
            if not menu_item and item_name.lower().endswith('s'):
                singular_name = item_name[:-1]
                menu_item = MenuItem.query.filter(MenuItem.name.ilike(f'{singular_name}')).first()
            
            # If still not found, try partial match
            if not menu_item:
                menu_item = MenuItem.query.filter(MenuItem.name.ilike(f'%{item_name}%')).first()
            
            # If still not found, try fuzzy matching
            if not menu_item:
                all_items = MenuItem.query.filter(MenuItem.is_available == True).all()
                for db_item in all_items:
                    if _items_match(item_name.lower(), db_item.name.lower()):
                        menu_item = db_item
                        break
            
            if not menu_item:
                # Get available menu items to suggest
                available_items = MenuItem.query.filter(MenuItem.is_available == True).all()
                if available_items:
                    item_names = [item.name for item in available_items[:5]]  # Show first 5
                    # Keep order active — preserve name/phone/address, only clear items
                    state = get_conversation_state()
                    state['current_order']['customer_name'] = name
                    state['current_order']['phone_number'] = phone
                    state['current_order']['address'] = address
                    state['current_order']['items_with_quantities'] = []
                    state['order_in_progress'] = True
                    save_conversation_state(state)
                    return f"Sorry, '{item_name}' is not available. Available items: {', '.join(item_names)}. Please choose from these."
                else:
                    return "Sorry, no menu items are currently available. Please contact the restaurant."
            
            if not menu_item.is_available:
                unavailable_items.append(item_name)
                continue
            
            price = menu_item.price * quantity
            total_price += price
            
            order_item = OrderItem(
                menu_item_id=menu_item.id,
                quantity=quantity,
                price_at_time=menu_item.price
            )
            order_items.append(order_item)
        
        if unavailable_items:
            return f"Sorry, the following items are currently unavailable: {', '.join(unavailable_items)}. Please choose different items."
        
        if not order_items:
            return "No valid items found for your order."
            
        # Calculate delivery charges (FREE delivery)
        delivery_charge = 0  # Always free delivery
        final_total = total_price + delivery_charge
        
        order = Order(
            name=name,
            phone=phone,
            address=address,
            total_price=final_total,
            payment_method=payment_method,
            status='Placed',
            created_at=datetime.now()
        )
        
        db.session.add(order)
        db.session.flush() # Get ID
        
        for item in order_items:
            item.order_id = order.id
            db.session.add(item)
            
        db.session.commit()
        
        from flask import url_for, request
        confirmation_url = url_for('customer.order_confirmation', order_id=order.id, _external=True)
        
        return f"Your order has been placed successfully! Order ID: {order.id}. Total: {final_total} PKR. Delivery time: 30-45 minutes. View your order at: {confirmation_url}"
        
    except Exception as e:
        db.session.rollback()
        return f"Failed to place order: {str(e)}"

# Legacy conversation_state for backward compatibility
conversation_state = {'current_order': {}}

def verify_order_access(order_id, provided_name):
    """
    Verifies if the provided name matches the order record.
    """
    order = Order.query.get(order_id)
    if not order:
        return False, f"Order {order_id} not found."
    
    if order.name.lower().strip() != provided_name.lower().strip():
        return False, "Sorry, this name does not match the order record."
    
    return True, order

def cancel_order(order_id, provided_name):
    """
    Cancels an order by ID after verification.
    """
    verified, result = verify_order_access(order_id, provided_name)
    if not verified:
        return result
    
    order = result
    try:
        if order.status == 'Cancelled':
            return f"Order {order_id} is already cancelled."
            
        order.status = 'Cancelled'
        db.session.commit()
        return f"Order {order_id} has been cancelled successfully."
    except Exception as e:
        db.session.rollback()
        return f"Error cancelling order: {str(e)}"

def rag_search(query):
    """
    Performs a RAG search on the uploaded documents.
    """
    try:
        results = query_vector_store(query)
        if not results:
            return "This information is not in the menu document."
        return "\n".join(results)
    except Exception as e:
        return "This information is not in the menu document."

def add_menu_item(name, description, price, category, image_url=""):
    """
    RESTRICTED: MenuItem table is READ-ONLY.
    """
    return "I can only fetch items from the MenuItem table. I cannot create, update, or delete menu items."

def update_order(order_id, provided_name, **kwargs):
    """
    Updates an existing order after verification.
    """
    verified, result = verify_order_access(order_id, provided_name)
    if not verified:
        return result
    
    order = result
    try:
        for key, value in kwargs.items():
            if hasattr(order, key) and key not in ['id', 'created_at']:  # Protect certain fields
                setattr(order, key, value)
        
        db.session.commit()
        return f"Order {order_id} updated successfully."
    except Exception as e:
        db.session.rollback()
        return f"Error updating order: {str(e)}"

def delete_order(order_id, provided_name):
    """
    Deletes an order after verification.
    """
    verified, result = verify_order_access(order_id, provided_name)
    if not verified:
        return result
    
    order = result
    try:
        # Delete associated items first (if cascade not set)
        OrderItem.query.filter_by(order_id=order_id).delete()
        
        db.session.delete(order)
        db.session.commit()
        return f"Order {order_id} deleted successfully."
    except Exception as e:
        db.session.rollback()
        return f"Error deleting order: {str(e)}"

def get_order(order_id, provided_name):
    """
    Retrieves order details after verification.
    """
    verified, result = verify_order_access(order_id, provided_name)
    if not verified:
        return result
    
    order = result
    items_str = ", ".join([f"{item.menu_item.name} (x{item.quantity})" for item in order.items])
    return f"Order ID: {order.id}\nName: {order.name}\nPhone: {order.phone}\nAddress: {order.address}\nStatus: {order.status}\nTotal: ${order.total_price:.2f}\nItems: {items_str}\nCreated: {order.created_at.strftime('%Y-%m-%d %H:%M')}"
