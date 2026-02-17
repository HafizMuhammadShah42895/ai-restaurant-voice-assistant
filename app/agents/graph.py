import os
from typing import TypedDict, Annotated, List, Union
from langgraph.graph import StateGraph, END
from langchain_core.messages import BaseMessage, HumanMessage, AIMessage, SystemMessage
from langchain_groq import ChatGroq
from app.agents.tools import (
    lookup_menu, get_menu_item_by_name, create_order, cancel_order, 
    rag_search, add_menu_item, update_order, delete_order, get_order,
    verify_order_access, create_order_with_payment,
    reset_order_state, update_order_field, get_missing_fields,
    parse_phone_number, parse_items_with_quantities, validate_payment_method,
    get_conversation_state, save_conversation_state
)
import json
import re

# Initialize LLM with English-only responses
llm = ChatGroq(
    temperature=0,
    model_name="llama-3.3-70b-versatile",
    groq_api_key=os.environ.get("GROQ_API_KEY")
)

# Global system message for English-only responses
ENGLISH_ONLY_PREFIX = "MANDATORY: Respond ONLY in English. Never use Urdu, Arabic, Hindi or any non-English language. Even if user writes in another language, you must reply in English only. "

class AgentState(TypedDict):
    messages: List[BaseMessage]
    next_step: str
    user_input: str
    db_permission_requested: bool
    order_verification_requested: bool

# --- Agent Nodes ---

def translation_agent(state: AgentState):
    """
    Translates user input to English if needed.
    """
    messages = state['messages']
    last_message = messages[-1].content
    
    # Check if message is already in English (simple heuristic)
    english_words = ['the', 'and', 'or', 'is', 'are', 'can', 'you', 'me', 'restaurant', 'menu', 'order']
    if any(word in last_message.lower() for word in english_words):
        # Already English, proceed to router
        return {"next_step": "router_agent"}
    
    # Translate to English with food-specific Urdu mappings
    translation_prompt = (
        "Translate the following text to English. "
        "IMPORTANT: If the text mentions food items, translate them to their standard English menu names. "
        "Common Urdu food translations: پیزہ = pizza, مرگریٹا/مارگریٹا = mint margarita, "
        "سموسہ/سموسے = samosa, برگر = chese bugger, آئس کریم = ice cream. "
        "Return ONLY the English translation, nothing else."
    )
    
    response = llm.invoke([SystemMessage(content=translation_prompt), HumanMessage(content=last_message)])
    translated_text = response.content.strip()
    
    # Replace the message with translated version
    state['messages'][-1] = HumanMessage(content=translated_text)
    
    return {"next_step": "router_agent"}

def router_agent(state: AgentState):
    """
    Gourmet Haven router - decides between general info (RAG) or database operations.
    """
    messages = state['messages']
    last_message = messages[-1].content.lower()
    
    print(f"DEBUG - Router processing: '{last_message}'")
    
    # Check if this is order verification input
    conv_state = get_conversation_state()
    if conv_state.get('pending_order_verification'):
        print("DEBUG - Routing to order_verification_agent")
        return {"next_step": "order_verification_agent"}
    
    # Check for specific menu queries (even during order)
    menu_db_keywords = ['show menu', 'see menu', 'menu items', 'what do you have', 'price of', 'cost of', 
                        'how much', 'available items', 'dish', 'beverage', 'starter', 'main course', 'dessert']
    # Only route to menu if it's a specific menu query
    if 'menu' in last_message or any(keyword in last_message for keyword in menu_db_keywords):
        print("DEBUG - Routing to menu_agent")
        return {"next_step": "menu_agent"}
    
    # Check if order is in progress - continue with order agent
    if conv_state.get('order_in_progress', False):
        print("DEBUG - Order in progress, routing to order_agent")
        return {"next_step": "order_agent"}
    
    # Order operations -> Database (improved matching)
    order_phrases = [
        'place order', 'place an order', 'want to order', 'wanted to order', 
        'order food', 'make an order', 'i want to place', 'want it to place',
        'i wanted to place', 'place a order', 'please order', 'order one', 'order two'
    ]
    
    # Check for order phrases
    for phrase in order_phrases:
        if phrase in last_message:
            print(f"DEBUG - Routing to order_agent (matched: '{phrase}')")
            return {"next_step": "order_agent"}
    
    # Check for order + action words
    if 'order' in last_message and any(word in last_message for word in ['place', 'want', 'wanted', 'make', 'get', 'please', 'like']):
        print("DEBUG - Routing to order_agent (order + action word)")
        return {"next_step": "order_agent"}
    
    # General restaurant info -> RAG Document
    print("DEBUG - Routing to info_agent (default)")
    return {"next_step": "info_agent"}

def menu_agent(state: AgentState):
    """
    Handles menu queries using database (MenuItem table).
    """
    messages = state['messages']
    last_message = messages[-1].content.lower()
    
    print(f"DEBUG - Menu agent processing: '{last_message}'")
    
    # Check for specific category requests
    if 'category' in last_message:
        categories = ['starter', 'main course', 'dessert', 'beverage']
        for cat in categories:
            if cat in last_message:
                result = lookup_menu(category=cat)
                return {"messages": [AIMessage(content=result)], "next_step": END}
        # Show all categories if no specific one found
        result = "Our menu categories are: Starter, Main Course, Dessert, Beverage. Which category would you like to see?"
    
    # Check for general menu requests
    elif any(word in last_message for word in ['menu', 'items', 'all items', 'show menu', 'tell me items']):
        result = lookup_menu()  # Show all items
    
    # Check for specific category names (including plural forms)
    elif any(cat in last_message for cat in ['starter', 'starters', 'main course', 'dessert', 'desserts', 'beverage', 'beverages', 'drink', 'drinks']):
        for cat in ['starter', 'main course', 'dessert', 'beverage']:
            if cat in last_message or (cat + 's') in last_message:
                result = lookup_menu(category=cat)
                break
    
    else:
        # Specific item search
        result = lookup_menu(messages[-1].content)
    
    return {"messages": [AIMessage(content=result)], "next_step": END}

def order_agent(state: AgentState):
    """
    Handles conversational order collection with state management.
    """
    messages = state['messages']
    last_message = messages[-1].content
    
    print(f"DEBUG - Order agent called with: '{last_message}'")
    
    # Check if this is order management (update/cancel/view/delete)
    if any(word in last_message.lower() for word in ['cancel', 'update', 'delete', 'view', 'check', 'status']):
        return handle_order_verification_request(last_message)
    
    # Handle conversational order collection
    return handle_conversational_order(last_message)

def handle_conversational_order(message):
    """
    Handle conversational order collection with persistent state.
    """
    state = get_conversation_state()
    
    # Start order process if not already started
    if not state.get('order_in_progress', False):
        print("DEBUG - Starting new order process")
        state['order_in_progress'] = True
        # Initialize order fields only if they don't already exist (preserves name/phone etc.)
        if 'current_order' not in state or not state['current_order']:
            state['current_order'] = {
                'customer_name': None,
                'phone_number': None,
                'address': None,
                'items_with_quantities': [],
                'payment_method': None
            }
        save_conversation_state(state)
    
    print(f"DEBUG - Processing order message: '{message}'")
    
    # Extract and update fields from current message
    extract_and_update_fields(message)
    
    # Check what's still missing
    missing = get_missing_fields()
    print(f"DEBUG - Missing fields: {missing}")
    
    if not missing:
        # All fields collected - process order
        from app.agents.tools import process_conversational_order
        result = process_conversational_order()
        return {"messages": [AIMessage(content=result)], "next_step": END}
    else:
        # Check if items field was just attempted but failed
        state = get_conversation_state()
        if 'items with quantities' in missing and 'last_item_attempt' in state:
            # Item not found - provide helpful message but KEEP existing info
            from app.models import MenuItem
            available_items = MenuItem.query.filter(MenuItem.is_available == True).limit(5).all()
            item_names = [item.name for item in available_items]
            prompt = f"Sorry, that item is not available. Here are some items from our menu: {', '.join(item_names)}. What would you like to order?"
            # Clear the flag but DON'T reset order state
            del state['last_item_attempt']
            save_conversation_state(state)
            return {"messages": [AIMessage(content=prompt)], "next_step": END}
        
        # Ask for the first missing field
        field_prompts = {
            'customer name': 'What is your name?',
            'phone number': 'What is your phone number?', 
            'address': 'What is your delivery address?',
            'items with quantities': 'What would you like to order?',
            'payment method (COD/Online)': 'How would you like to pay? COD or Online?'
        }
        
        next_field = missing[0]
        prompt = field_prompts.get(next_field, f'Please provide your {next_field}.')
        return {"messages": [AIMessage(content=prompt)], "next_step": END}

def extract_and_update_fields(message):
    """
    Extract and update order fields from the current message using LLM.
    """
    print(f"DEBUG - Extracting from: '{message}'")
    
    state = get_conversation_state()
    
    # Extract customer name using LLM
    if not state['current_order']['customer_name']:
        system_prompt = (
            "Extract the customer name from the message. Look for names in any language, spelled out letters (M-A-S-A-B), or variations. "
            "Return only the name, nothing else. If no name found, return 'NONE'. ALWAYS respond in English."
        )
        
        try:
            full_prompt = ENGLISH_ONLY_PREFIX + system_prompt
            response = llm.invoke([SystemMessage(content=full_prompt), HumanMessage(content=message)])
            extracted_name = response.content.strip()
            
            if extracted_name != 'NONE' and len(extracted_name) > 1:
                print(f"DEBUG - LLM extracted name: '{extracted_name}'")
                update_order_field('customer_name', extracted_name)
        except Exception as e:
            print(f"DEBUG - Name extraction failed: {e}")
    
    # Extract phone number using LLM
    if not state['current_order']['phone_number']:
        system_prompt = (
            "Extract ONLY the phone number from the message. Look for digits, spelled out numbers, or phone patterns. "
            "Return ONLY digits (10-11 digits). If no phone found, return 'NONE'. Do not return explanations. ALWAYS respond in English."
        )
        
        try:
            full_prompt = ENGLISH_ONLY_PREFIX + system_prompt
            response = llm.invoke([SystemMessage(content=full_prompt), HumanMessage(content=message)])
            extracted_phone = response.content.strip()
            
            if extracted_phone != 'NONE' and extracted_phone.replace('-', '').replace(' ', '').isdigit() and len(extracted_phone.replace('-', '').replace(' ', '')) >= 10:
                print(f"DEBUG - LLM extracted phone: '{extracted_phone}'")
                update_order_field('phone_number', extracted_phone)
        except Exception as e:
            print(f"DEBUG - Phone extraction failed: {e}")
    
    # Extract address using LLM
    if not state['current_order']['address']:
        system_prompt = (
            "Extract ONLY the delivery address from the message. Look for street addresses, locations. "
            "Return ONLY the address. If no address found, return 'NONE'. Do not return explanations. ALWAYS respond in English."
        )
        
        try:
            full_prompt = ENGLISH_ONLY_PREFIX + system_prompt
            response = llm.invoke([SystemMessage(content=full_prompt), HumanMessage(content=message)])
            extracted_address = response.content.strip()
            
            if extracted_address != 'NONE' and len(extracted_address) > 5 and not extracted_address.startswith('There is'):
                print(f"DEBUG - LLM extracted address: '{extracted_address}'")
                update_order_field('address', extracted_address)
        except Exception as e:
            print(f"DEBUG - Address extraction failed: {e}")
    
    # Extract items using LLM with menu context
    if not state['current_order']['items_with_quantities']:
        from app.models import MenuItem
        menu_items = MenuItem.query.filter(MenuItem.is_available == True).all()
        menu_list = [f"{item.name} - {item.price} PKR" for item in menu_items]
        menu_context = "\n".join(menu_list)
        
        system_prompt = (
            f"Extract food items and quantities from the message. Available menu items:\n{menu_context}\n\n"
            "CRITICAL RULES:\n"
            "1. Match user input to the CLOSEST available menu item from the list above.\n"
            "2. Handle misspellings and partial names: 'margherita'/'margarita'/'marghrita' → 'Mint Margarita'.\n"
            "3. 'burger'/'cheeseburger'/'cheese burger' → 'chese bugger'.\n"
            "4. Use EXACT item names from the menu list above in your response.\n"
            "5. The word 'and' separates items, NOT part of item names.\n"
            "6. Example: 'one pizza and one mint margarita' = [[\"Pizza\", 1], [\"Mint Margarita\", 1]].\n"
            "Return JSON format: [[\"exact_menu_item_name\", quantity], ...].\n"
            "If no items match any menu item, return 'NONE'. ALWAYS respond in English."
        )
        
        try:
            full_prompt = ENGLISH_ONLY_PREFIX + system_prompt
            response = llm.invoke([SystemMessage(content=full_prompt), HumanMessage(content=message)])
            extracted_items = response.content.strip()
            print(f"DEBUG - LLM items raw: '{extracted_items}'")
            
            # Clean markdown and fix quotes
            extracted_items = extracted_items.replace('```json', '').replace('```', '').strip()
            extracted_items = extracted_items.replace("'", '"')  # Replace single quotes with double quotes
            
            if extracted_items != 'NONE' and '[' in extracted_items:
                import json
                items = json.loads(extracted_items)
                if items and len(items) > 0:
                    print(f"DEBUG - LLM extracted items: {items}")
                    update_order_field('items_with_quantities', items)
                    return
            else:
                # Check if user mentioned a specific food item (not just order phrases)
                msg_lower = message.lower()
                order_start_phrases = ['place an order', 'place order', 'want to place', 'wanted to place', 'make an order']
                is_order_start = any(phrase in msg_lower for phrase in order_start_phrases)
                
                # Only flag if it's NOT an order start phrase AND contains item-like words
                if not is_order_start and any(word in msg_lower for word in ['pasta', 'pizza', 'burger', 'biryani', 'chicken', 'beef']):
                    state['last_item_attempt'] = True
                    save_conversation_state(state)
        except Exception as e:
            print(f"DEBUG - LLM extraction failed: {e}, trying fallback")
            # Fallback to regex parsing
            items = parse_items_with_quantities(message)
            if items:
                print(f"DEBUG - Fallback extracted items: {items}")
                update_order_field('items_with_quantities', items)
            else:
                # Check if user mentioned a specific food item (not just order phrases)
                msg_lower = message.lower()
                order_start_phrases = ['place an order', 'place order', 'want to place', 'wanted to place', 'make an order']
                is_order_start = any(phrase in msg_lower for phrase in order_start_phrases)
                
                # Only flag if it's NOT an order start phrase AND contains item-like words
                if not is_order_start and any(word in msg_lower for word in ['pasta', 'pizza', 'burger', 'biryani', 'chicken', 'beef']):
                    state['last_item_attempt'] = True
                    save_conversation_state(state)
    
    # Extract payment method using LLM
    if not state['current_order']['payment_method']:
        system_prompt = (
            "Extract the payment method from the message. Look for COD, cash, online, card, digital payment mentions. "
            "Return only 'COD' or 'Online', nothing else. If no payment method found, return 'NONE'. ALWAYS respond in English."
        )
        
        try:
            full_prompt = ENGLISH_ONLY_PREFIX + system_prompt
            response = llm.invoke([SystemMessage(content=full_prompt), HumanMessage(content=message)])
            extracted_payment = response.content.strip()
            
            if extracted_payment in ['COD', 'Online']:
                print(f"DEBUG - LLM extracted payment: '{extracted_payment}'")
                update_order_field('payment_method', extracted_payment)
        except Exception as e:
            print(f"DEBUG - Payment extraction failed: {e}")

def handle_order_verification_request(request):
    """
    Requests order verification before allowing order operations.
    """
    state = get_conversation_state()
    state['pending_order_verification'] = request
    save_conversation_state(state)
    response = "To access your order, please provide your order number and the name used when placing the order."
    return {"messages": [AIMessage(content=response)], "next_step": END}

def order_verification_agent(state: AgentState):
    """
    Handles order verification process.
    """
    messages = state['messages']
    last_message = messages[-1].content
    
    # Extract order ID and name from user input
    system_prompt = (
        "Extract order ID (number) and customer name from the user input. "
        "Return JSON: {'order_id': number, 'name': 'customer_name'} "
        "If either is missing, return: {'error': 'missing_info'}. ALWAYS respond in English."
    )
    
    english_constraint = (
        "STRICT RULE: You MUST respond in English only. Never use Urdu, Arabic, Hindi, or any non-English words. "
        "Example: If asked about restaurant, say 'Gourmet Haven is our restaurant with Starter, Main Course, Dessert, and Beverage categories.'"
    )
    messages_to_send = [
        SystemMessage(content=english_constraint),
        SystemMessage(content=system_prompt),
        HumanMessage(content=last_message)
    ]
    response = llm.invoke(messages_to_send)
    
    try:
        data = json.loads(response.content)
        
        if 'error' in data:
            return {"messages": [AIMessage(content="Please provide both your order number and the name used when placing the order.")], "next_step": END}
        
        order_id = data.get('order_id')
        name = data.get('name')
        
        # Verify access
        verified, result = verify_order_access(order_id, name)
        
        if not verified:
            state = get_conversation_state()
            state['pending_order_verification'] = None
            save_conversation_state(state)
            return {"messages": [AIMessage(content=result)], "next_step": END}
        
        # Access granted, perform the original operation
        state = get_conversation_state()
        original_request = state['pending_order_verification']
        state['pending_order_verification'] = None
        save_conversation_state(state)
        
        return perform_verified_order_operation(original_request, order_id, name)
        
    except json.JSONDecodeError:
        return {"messages": [AIMessage(content="Please provide both your order number and the name used when placing the order.")], "next_step": END}

def info_agent(state: AgentState):
    """
    Handles general restaurant information using RAG document.
    """
    messages = state['messages']
    last_message = messages[-1].content
    
    # Gourmet Haven restaurant information
    restaurant_info = """
    Restaurant: Gourmet Haven
    Menu Categories: Starter, Main Course, Dessert, Beverage
    Order Cancellation: Allowed within 10 minutes
    Delivery Charges: Free above 2000 PKR
    Delivery Time: 30–45 minutes
    Support: 0345 0976304 | hafizmuhammadshah11@gmail.com
    """
    
    system_prompt = (
        "You are the AI assistant for Gourmet Haven restaurant. "
        "Answer the user's question using ONLY the provided restaurant information. "
        "Be friendly and helpful. Keep responses short and clear. "
        f"Restaurant Information: {restaurant_info}"
    )
    
    response = llm.invoke([SystemMessage(content=system_prompt), HumanMessage(content=last_message)])
    return {"messages": [response], "next_step": END}







def perform_verified_order_operation(request, order_id, name):
    """
    Performs order operations after verification.
    """
    request_lower = request.lower()
    
    if 'cancel' in request_lower:
        result = cancel_order(order_id, name)
    elif 'delete' in request_lower:
        result = delete_order(order_id, name)
    elif 'update' in request_lower:
        # For updates, we'd need to extract what to update
        result = "What would you like to update in your order? (e.g., address, phone, special notes)"
    elif any(word in request_lower for word in ['view', 'check', 'show', 'get']):
        result = get_order(order_id, name)
    else:
        result = "I'm not sure what operation you want to perform on this order."
    
    return {"messages": [AIMessage(content=result)], "next_step": END}

def response_agent(state: AgentState):
    """
    Simple response agent for direct messages.
    """
    message = state.get('user_input', 'How can I help you today?')
    return {"messages": [AIMessage(content=message)], "next_step": END}

def support_agent(state: AgentState):
    """
    Handles support and complaint queries.
    """
    messages = state['messages']
    last_message = messages[-1].content
    
    system_prompt = (
        "IMPORTANT: You must ONLY respond in English language, regardless of what language the user uses. "
        "You are a friendly restaurant support agent. "
        "Listen to complaints and concerns with empathy. "
        "Offer helpful, understanding responses. "
        "Keep responses short and caring. "
        "If they need specific help with orders, guide them to provide order details."
    )
    
    response = llm.invoke([SystemMessage(content=system_prompt), HumanMessage(content=last_message)])
    return {"messages": [response], "next_step": END}

# --- Graph Construction ---

workflow = StateGraph(AgentState)

# Add all nodes
workflow.add_node("router_agent", router_agent)
workflow.add_node("menu_agent", menu_agent)
workflow.add_node("order_agent", order_agent)
workflow.add_node("order_verification_agent", order_verification_agent)
workflow.add_node("info_agent", info_agent)
workflow.add_node("support_agent", support_agent)

# Add translation node
workflow.add_node("translation_agent", translation_agent)

# Set entry point to translation
workflow.set_entry_point("translation_agent")

# Add edge from translation to router
workflow.add_conditional_edges(
    "translation_agent",
    lambda x: x['next_step'],
    {"router_agent": "router_agent"}
)

# Add conditional edges from router
workflow.add_conditional_edges(
    "router_agent",
    lambda x: x['next_step'],
    {
        "menu_agent": "menu_agent",
        "order_agent": "order_agent",
        "order_verification_agent": "order_verification_agent",
        "info_agent": "info_agent",
        "support_agent": "support_agent"
    }
)

# All nodes end the conversation
workflow.add_edge("menu_agent", END)
workflow.add_edge("order_agent", END)
workflow.add_edge("order_verification_agent", END)
workflow.add_edge("info_agent", END)
workflow.add_edge("support_agent", END)

app_graph = workflow.compile()
