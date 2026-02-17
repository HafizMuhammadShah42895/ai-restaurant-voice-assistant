from app import create_app, db
from app.models import AdminUser, MenuItem, Order, OrderItem, Payment
from dotenv import load_dotenv

load_dotenv()

app = create_app()

@app.shell_context_processor
def make_shell_context():
    return {'db': db, 'AdminUser': AdminUser, 'MenuItem': MenuItem, 'Order': Order}

if __name__ == '__main__':
    app.run(debug=True)
