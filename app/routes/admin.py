from flask import Blueprint, render_template, redirect, url_for, flash, request, current_app
from flask_login import login_required, current_user
from app import db
from app.models import MenuItem, Order, OrderItem, MenuItemImage
from flask_wtf import FlaskForm
from wtforms import StringField, FloatField, TextAreaField, FileField, BooleanField, SubmitField, SelectField
from wtforms.validators import DataRequired
from werkzeug.utils import secure_filename
import os

bp = Blueprint('admin', __name__, url_prefix='/admin')

class MenuItemForm(FlaskForm):
    name = StringField('Name', validators=[DataRequired()])
    description = TextAreaField('Description')
    price = FloatField('Price', validators=[DataRequired()])
    category = SelectField('Category', choices=[('Starter', 'Starter'), ('Main Course', 'Main Course'), ('Dessert', 'Dessert'), ('Beverage', 'Beverage')], validators=[DataRequired()])
    image = FileField('Image')
    is_available = BooleanField('Available', default=True)
    submit = SubmitField('Save')

@bp.route('/dashboard')
@login_required
def dashboard():
    total_orders = Order.query.count()
    total_sales = db.session.query(db.func.sum(Order.total_price)).scalar() or 0.0
    return render_template('admin/dashboard.html', title='Dashboard', total_orders=total_orders, total_sales=total_sales)

@bp.route('/menu')
@login_required
def menu_list():
    items = MenuItem.query.all()
    return render_template('admin/menu_list.html', title='Menu Management', items=items)

@bp.route('/menu/add', methods=['GET', 'POST'])
@login_required
def menu_add():
    form = MenuItemForm()
    if form.validate_on_submit():
        filename = None
        if form.image.data:
            file = form.image.data
            filename = secure_filename(file.filename)
            file.save(os.path.join(current_app.config['UPLOAD_FOLDER'], filename))
        
        item = MenuItem(
            name=form.name.data,
            description=form.description.data,
            price=form.price.data,
            category=form.category.data,
            image_url=filename,
            is_available=form.is_available.data
        )
        db.session.add(item)
        db.session.commit()
        flash('Menu item added successfully!')
        return redirect(url_for('admin.menu_list'))
    return render_template('admin/menu_form.html', title='Add Menu Item', form=form)

@bp.route('/menu/edit/<int:id>', methods=['GET', 'POST'])
@login_required
def menu_edit(id):
    item = MenuItem.query.get_or_404(id)
    form = MenuItemForm(obj=item)
    if form.validate_on_submit():
        if form.image.data:
            file = form.image.data
            filename = secure_filename(file.filename)
            file.save(os.path.join(current_app.config['UPLOAD_FOLDER'], filename))
            item.image_url = filename
        
        item.name = form.name.data
        item.description = form.description.data
        item.price = form.price.data
        item.category = form.category.data
        item.is_available = form.is_available.data
        db.session.commit()
        flash('Menu item updated successfully!')
        return redirect(url_for('admin.menu_list'))
    return render_template('admin/menu_form.html', title='Edit Menu Item', form=form)

@bp.route('/menu/delete/<int:id>')
@login_required
def menu_delete(id):
    item = MenuItem.query.get_or_404(id)
    db.session.delete(item)
    db.session.commit()
    flash('Menu item deleted.')
    return redirect(url_for('admin.menu_list'))

@bp.route('/menu/detail/<int:id>', methods=['GET', 'POST'])
@login_required
def menu_detail(id):
    item = MenuItem.query.get_or_404(id)
    if request.method == 'POST':
        if 'images' in request.files:
            files = request.files.getlist('images')
            for file in files:
                if file and file.filename:
                    filename = secure_filename(file.filename)
                    file.save(os.path.join(current_app.config['UPLOAD_FOLDER'], filename))
                    img = MenuItemImage(menu_item_id=item.id, image_url=filename)
                    db.session.add(img)
            db.session.commit()
            flash('Images uploaded successfully!')
        return redirect(url_for('admin.menu_detail', id=id))
    return render_template('admin/menu_detail.html', title=item.name, item=item)

@bp.route('/menu/delete_image/<int:id>')
@login_required
def delete_image(id):
    image = MenuItemImage.query.get_or_404(id)
    menu_item_id = image.menu_item_id
    db.session.delete(image)
    db.session.commit()
    flash('Image deleted.')
    return redirect(url_for('admin.menu_detail', id=menu_item_id))

@bp.route('/orders')
@login_required
def order_list():
    orders = Order.query.order_by(Order.created_at.desc()).all()
    return render_template('admin/order_list.html', title='Order Management', orders=orders)

@bp.route('/orders/<int:id>')
@login_required
def order_detail(id):
    order = Order.query.get_or_404(id)
    return render_template('admin/order_detail.html', title='Order Details', order=order)

@bp.route('/update_order_status/<int:id>/<status>')
@login_required
def update_order_status(id, status):
    order = Order.query.get_or_404(id)
    if status in ['Placed', 'Preparing', 'Out for Delivery', 'Delivered', 'Cancelled']:
        order.status = status
        db.session.commit()
        flash(f'Order status updated to {status}.')
    else:
        flash('Invalid status.')
    return redirect(url_for('admin.order_detail', id=id))

@bp.route('/update_payment_status/<int:id>/<status>')
@login_required
def update_payment_status(id, status):
    order = Order.query.get_or_404(id)
    if status in ['Pending', 'Paid', 'Failed', 'Refunded']:
        order.payment_status = status
        db.session.commit()
        flash(f'Payment status updated to {status}.')
    else:
        flash('Invalid payment status.')
    return redirect(url_for('admin.order_detail', id=id))
