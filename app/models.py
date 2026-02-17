from datetime import datetime, timezone, timedelta
from werkzeug.security import generate_password_hash, check_password_hash
from flask_login import UserMixin
from app import db, login

class AdminUser(UserMixin, db.Model):
    __tablename__ = 'admin_users'
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(64), index=True, unique=True)
    email = db.Column(db.String(120), index=True, unique=True)
    password_hash = db.Column(db.String(256))

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    def __repr__(self):
        return f'<AdminUser {self.username}>'

@login.user_loader
def load_user(id):
    return AdminUser.query.get(int(id))

class MenuItem(db.Model):
    __tablename__ = 'menu_items'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(64), index=True)
    description = db.Column(db.String(256))
    price = db.Column(db.Float)
    category = db.Column(db.String(64), index=True)
    image_url = db.Column(db.String(256))
    is_available = db.Column(db.Boolean, default=True)
    images = db.relationship('MenuItemImage', backref='menu_item', lazy='dynamic', cascade='all, delete-orphan')

    def __repr__(self):
        return f'<MenuItem {self.name}>'

class MenuItemImage(db.Model):
    __tablename__ = 'menu_item_images'
    id = db.Column(db.Integer, primary_key=True)
    menu_item_id = db.Column(db.Integer, db.ForeignKey('menu_items.id'))
    image_url = db.Column(db.String(256))
    created_at = db.Column(db.DateTime, default=lambda: datetime.now())

    def __repr__(self):
        return f'<MenuItemImage {self.id}>'

class Order(db.Model):
    __tablename__ = 'orders'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(64))
    email = db.Column(db.String(120))
    phone = db.Column(db.String(20))
    address = db.Column(db.String(256))
    status = db.Column(db.String(20), default='Placed') # Placed, Preparing, Out for Delivery, Delivered, Cancelled
    total_price = db.Column(db.Float)
    payment_method = db.Column(db.String(20)) # Online, COD
    payment_status = db.Column(db.String(20), default='Pending') # Pending, Paid, Failed
    special_note = db.Column(db.String(256))
    created_at = db.Column(db.DateTime, default=lambda: datetime.now())
    items = db.relationship('OrderItem', backref='order', lazy='dynamic')

    def __repr__(self):
        return f'<Order {self.id}>'

class OrderItem(db.Model):
    __tablename__ = 'order_items'
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey('orders.id'))
    menu_item_id = db.Column(db.Integer, db.ForeignKey('menu_items.id'))
    quantity = db.Column(db.Integer)
    price_at_time = db.Column(db.Float)

    menu_item = db.relationship('MenuItem')

class Payment(db.Model):
    __tablename__ = 'payments'
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey('orders.id'))
    transaction_id = db.Column(db.String(100))
    amount = db.Column(db.Float)
    provider = db.Column(db.String(20))
    status = db.Column(db.String(20))
    created_at = db.Column(db.DateTime, default=lambda: datetime.now())
