from flask import Blueprint, render_template, redirect, url_for, flash, session, request
from app import db
from app.models import MenuItem, Order, OrderItem, MenuItemImage
from datetime import datetime
import stripe
from flask import current_app
from flask_mail import Message
from app import db, mail

bp = Blueprint('customer', __name__)

@bp.route('/')
def index():
    categories = ['Starter', 'Main Course', 'Dessert', 'Beverage']
    items = MenuItem.query.filter_by(is_available=True).all()
    return render_template('customer/index.html', title='Home', items=items, categories=categories)

@bp.route('/menu')
def menu():
    categories = ['Starter', 'Main Course', 'Dessert', 'Beverage']
    items = MenuItem.query.filter_by(is_available=True).all()
    return render_template('customer/menu.html', title='Menu', items=items, categories=categories)

@bp.route('/add_to_cart/<int:item_id>')
def add_to_cart(item_id):
    if 'cart' not in session:
        session['cart'] = {}
    
    cart = session['cart']
    str_id = str(item_id)
    
    if str_id in cart:
        cart[str_id] += 1
    else:
        cart[str_id] = 1
    
    session.modified = True
    flash('Item added to cart.')
    return redirect(request.referrer or url_for('customer.index'))

@bp.route('/cart')
def cart():
    if 'cart' not in session or not session['cart']:
        return render_template('customer/cart.html', title='Cart', items=[], total=0)
    
    cart_items = []
    total = 0
    
    for item_id, quantity in session['cart'].items():
        item = MenuItem.query.get(int(item_id))
        if item:
            item_total = item.price * quantity
            total += item_total
            cart_items.append({
                'item': item,
                'quantity': quantity,
                'total': item_total
            })
            
    return render_template('customer/cart_modern.html', title='Cart', items=cart_items, total=total)

@bp.route('/update_cart/<int:item_id>/<action>')
def update_cart(item_id, action):
    if 'cart' not in session:
        return redirect(url_for('customer.cart'))
    
    cart = session['cart']
    str_id = str(item_id)
    
    if str_id in cart:
        if action == 'increase':
            cart[str_id] += 1
        elif action == 'decrease':
            cart[str_id] -= 1
            if cart[str_id] <= 0:
                del cart[str_id]
        elif action == 'remove':
            del cart[str_id]
            
        session.modified = True
    
    return redirect(url_for('customer.cart'))

@bp.route('/checkout', methods=['GET', 'POST'])
def checkout():
    print(f"Session cart: {session.get('cart', 'No cart in session')}")
    if 'cart' not in session or not session['cart']:
        flash('Your cart is empty. Please add items to cart before checkout.')
        return redirect(url_for('customer.index'))
    
    stripe.api_key = current_app.config['STRIPE_SECRET_KEY']
    
    # Calculate total for PaymentIntent
    total_price = 0
    for item_id, quantity in session['cart'].items():
        item = MenuItem.query.get(int(item_id))
        if item:
            total_price += item.price * quantity
            
    if request.method == 'POST':
        print("POST request received")
        print(f"Form data: {request.form}")
        name = request.form.get('name')
        email = request.form.get('email')
        phone = request.form.get('phone')
        address = request.form.get('address')
        print(f"Extracted: name={name}, email={email}, phone={phone}, address={address}")
        
        # Validate delivery address distance
        from app.agents.tools import validate_delivery_address
        is_valid, message = validate_delivery_address(address)
        if not is_valid:
            return render_template('customer/checkout_modern.html', 
                                 title='Checkout',
                                 error_message=message,
                                 form_data={'name': name, 'email': email, 'phone': phone, 'address': address},
                                 client_secret=None,
                                 stripe_publishable_key=current_app.config.get('STRIPE_PUBLISHABLE_KEY', ''),
                                 total_price=total_price)
        
        # Create Order
        payment_method = request.form.get('paymentMethod')
        payment_status = 'Pending'
        
        if payment_method == 'card':
            payment_method = 'Card'
            payment_status = 'Paid' # Assumed success from Stripe frontend flow
        else:
            payment_method = 'COD'
            
        try:
            order = Order(
                name=name,
                email=email,
                phone=phone,
                address=address,
                total_price=total_price,
                payment_method=payment_method,
                status='Placed',
                payment_status=payment_status
            )
            db.session.add(order)
            db.session.commit()
            
            # Create Order Items
            for item_id, quantity in session['cart'].items():
                item = MenuItem.query.get(int(item_id))
                if item:
                    order_item = OrderItem(
                        order_id=order.id,
                        menu_item_id=item.id,
                        quantity=quantity,
                        price_at_time=item.price
                    )
                    db.session.add(order_item)
            
            db.session.commit()
            
            # Send Email Notification
            try:
                msg = Message(f'Order Confirmation #{order.id}',
                              recipients=[email])
                confirmation_url = url_for('customer.order_confirmation', order_id=order.id, _external=True)
                msg.body = f"""Dear {name},

Thank you for your order!

Order ID: #{order.id}
Total Amount: ${total_price:.2f}
Payment Method: {payment_method}

You can view your order details and track delivery here:
{confirmation_url}

IMPORTANT: You can change your delivery address within 10 minutes of placing the order by visiting the link above.

We are preparing your food and it will be delivered in 30-45 minutes.

Regards,
Restaurant Team"""
                mail.send(msg)
            except Exception as e:
                print(f"Failed to send email: {e}")
            
            # Clear cart
            session.pop('cart', None)
            
            print(f"Order created successfully: {order.id}")
            return redirect(url_for('customer.order_confirmation', order_id=order.id))
            
        except Exception as e:
            db.session.rollback()
            flash(f'An error occurred while processing your order: {str(e)}')
            return redirect(url_for('customer.checkout'))
    
    # Create PaymentIntent for GET request
    client_secret = None
    stripe_publishable_key = current_app.config.get('STRIPE_PUBLISHABLE_KEY', '')
    
    try:
        if total_price > 0 and stripe.api_key:
            intent = stripe.PaymentIntent.create(
                amount=int(total_price * 100), # Amount in cents
                currency='usd',
                automatic_payment_methods={
                    'enabled': True,
                },
            )
            client_secret = intent.client_secret
        else:
            print(f"Skipping Stripe PaymentIntent: total_price={total_price}, stripe_key_set={bool(stripe.api_key)}")
    except Exception as e:
        print(f'Error initializing payment: {str(e)}')
        flash('Payment system temporarily unavailable. You can still place COD orders.')
        
    return render_template('customer/checkout_modern.html', 
                         title='Checkout', 
                         client_secret=client_secret, 
                         stripe_publishable_key=stripe_publishable_key,
                         total_price=total_price,
                         error_message=None,
                         form_data={})

@bp.route('/test_checkout')
def test_checkout():
    """Test route to add sample items to cart and redirect to checkout"""
    # Add sample items to cart for testing
    session['cart'] = {'1': 2, '2': 1}  # item_id: quantity
    session.modified = True
    flash('Test items added to cart for checkout testing.')
    return redirect(url_for('customer.checkout'))

@bp.route('/order_confirmation/<int:order_id>')
def order_confirmation(order_id):
    order = Order.query.get_or_404(order_id)
    return render_template('customer/order_confirmation.html', title='Order Confirmation', order=order, now=datetime.now())

@bp.route('/update_order_address/<int:order_id>', methods=['POST'])
def update_order_address(order_id):
    order = Order.query.get_or_404(order_id)
    
    # Check if within 10 minutes
    time_diff = (datetime.now() - order.created_at).total_seconds() / 60
    if time_diff > 10:
        return {'error': 'Address can only be changed within 10 minutes of order placement'}, 400
    
    data = request.get_json()
    new_address = data.get('address', '').strip()
    
    if not new_address:
        return {'error': 'Address cannot be empty'}, 400
    
    # Validate delivery address distance
    from app.agents.tools import validate_delivery_address
    is_valid, message = validate_delivery_address(new_address)
    if not is_valid:
        return {'error': message}, 400
    
    try:
        order.address = new_address
        db.session.commit()
        return {'message': 'Address updated successfully', 'new_address': new_address}, 200
    except Exception as e:
        db.session.rollback()
        return {'error': f'Failed to update address: {str(e)}'}, 500

@bp.route('/track_order/<int:order_id>')
def track_order(order_id):
    order = Order.query.get_or_404(order_id)
    return render_template('customer/track_order.html', title='Track Order', order=order, now=datetime.now())

@bp.route('/item/<int:id>')
def item_detail(id):
    item = MenuItem.query.get_or_404(id)
    return render_template('customer/item_detail.html', title=item.name, item=item)
