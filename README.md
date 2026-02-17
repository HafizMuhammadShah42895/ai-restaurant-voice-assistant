# 🍽️ AI-Powered Restaurant Voice Assistant

An intelligent voice-based ordering system for restaurants that uses conversational AI to take orders, answer questions, and manage deliveries. Built with Flask, LangGraph, and Groq LLM.

## 📌 Description

This project solves the problem of manual order taking in restaurants by providing an AI voice assistant that can:
- Understand natural language in multiple languages (English, Urdu, Arabic)
- Take orders conversationally without rigid forms
- Answer menu and restaurant policy questions
- Validate delivery addresses and calculate distances
- Process payments via Stripe or Cash on Delivery
- Send order confirmations via email

## ✨ Features

- **🎤 Voice-Based Ordering**: Natural conversation flow for placing orders
- **🌍 Multi-Language Support**: Automatic translation from Urdu/Arabic to English
- **🤖 AI-Powered Agents**: Multiple specialized agents for different tasks (menu, orders, info)
- **📄 RAG Document Search**: Upload PDFs for AI to answer questions from documents
- **🗺️ Address Validation**: Automatic distance calculation using geopy
- **💳 Payment Integration**: Stripe payment gateway + Cash on Delivery
- **📧 Email Notifications**: Order confirmations with tracking links
- **⏰ Address Change Window**: 10-minute window to update delivery address
- **📊 Admin Dashboard**: Manage menu items, orders, and view analytics
- **🖼️ Image Gallery**: Multiple images per menu item
- **🔍 Smart Item Matching**: Handles typos and variations in item names
- **📱 Responsive Design**: Works on desktop and mobile devices

## 🛠️ Tech Stack

**Backend:**
- Python 3.13
- Flask (Web Framework)
- Flask-SQLAlchemy (ORM)
- Flask-Login (Authentication)
- Flask-Migrate (Database Migrations)
- MySQL (Database)

**AI & ML:**
- LangGraph (Agent Orchestration)
- LangChain (LLM Framework)
- Groq API (LLM - llama-3.3-70b-versatile)
- Cartesia API (Text-to-Speech)
- HuggingFace Embeddings (all-MiniLM-L6-v2)
- ChromaDB (Vector Database)

**Payment & Communication:**
- Stripe (Payment Gateway)
- Flask-Mail (Email)
- Geopy (Address Validation)

**Frontend:**
- HTML5, CSS3, JavaScript
- Bootstrap-inspired custom CSS
- Font Awesome Icons

## 📦 Installation Steps

### Prerequisites
- Python 3.10+
- MySQL Server
- Git

### 1. Clone the Repository
```bash
git clone https://github.com/yourusername/voice-assistant-restaurant.git
cd voice-assistant-restaurant
```

### 2. Create Virtual Environment
```bash
python -m venv venv

# Windows
venv\Scripts\activate

# Linux/Mac
source venv/bin/activate
```

### 3. Install Dependencies
```bash
pip install -r requirements.txt
```

### 4. Set Up Environment Variables
```bash
# Copy the example file
cp .env.example .env

# Edit .env and add your API keys and configuration
```

Required environment variables:
- `GROQ_API_KEY` - Get from [Groq Console](https://console.groq.com)
- `CARTESIA_API_KEY` - Get from [Cartesia](https://cartesia.ai)
- `STRIPE_SECRET_KEY` & `STRIPE_PUBLISHABLE_KEY` - Get from [Stripe Dashboard](https://dashboard.stripe.com)
- `MAIL_USERNAME` & `MAIL_PASSWORD` - Gmail credentials (use App Password)
- `DATABASE_URL` - MySQL connection string

### 5. Set Up Database
```bash
# Create MySQL database
mysql -u root -p
CREATE DATABASE voice_agent;
EXIT;

# Run migrations
flask db upgrade
```

### 6. Create Admin User
```bash
python
>>> from app import create_app, db
>>> from app.models import AdminUser
>>> app = create_app()
>>> with app.app_context():
...     admin = AdminUser(username='admin', email='admin@example.com')
...     admin.set_password('your-password')
...     db.session.add(admin)
...     db.session.commit()
>>> exit()
```

### 7. Run the Application
```bash
python run.py
```

Visit `http://localhost:5000`

## 🚀 Usage

### For Customers:
1. **Browse Menu**: Visit `/menu` to see available items
2. **Voice Assistant**: Click on voice assistant to place orders via conversation
3. **Place Order**: Provide name, phone, address, and items
4. **Track Order**: Receive email with tracking link
5. **Change Address**: Update address within 10 minutes of order

### For Admins:
1. **Login**: Visit `/auth/login`
2. **Dashboard**: View orders and sales statistics
3. **Manage Menu**: Add/edit/delete menu items with multiple images
4. **Manage Orders**: Update order status and payment status
5. **Upload Documents**: Upload PDFs for RAG-based Q&A

### Voice Assistant Commands:
- "I want to place an order"
- "Show me the menu"
- "What are your restaurant hours?"
- "Cancel my order" (requires order ID and name)
- "What's in the starters category?"

## 📁 Project Structure

```
voice-assistant-restaurant/
├── app/
│   ├── agents/              # AI agent logic
│   │   ├── graph.py         # LangGraph workflow
│   │   └── tools.py         # Helper functions
│   ├── rag/                 # RAG document processing
│   │   ├── ingest.py        # PDF ingestion
│   │   └── retrieve.py      # Vector search
│   ├── routes/              # Flask routes
│   │   ├── admin.py         # Admin panel
│   │   ├── auth.py          # Authentication
│   │   ├── customer.py      # Customer pages
│   │   └── voice.py         # Voice assistant API
│   ├── static/              # CSS, JS, images
│   ├── templates/           # HTML templates
│   ├── __init__.py          # App factory
│   └── models.py            # Database models
├── migrations/              # Database migrations
├── chroma_db/              # Vector database (gitignored)
├── uploads/                # Uploaded files (gitignored)
├── .env                    # Environment variables (gitignored)
├── .env.example            # Example environment file
├── .gitignore              # Git ignore rules
├── config.py               # Configuration
├── requirements.txt        # Python dependencies
└── run.py                  # Application entry point
```

## 🔐 Security Notes

- Never commit `.env` file to Git
- Use strong passwords for admin accounts
- Keep API keys secure
- Use HTTPS in production
- Enable CSRF protection (Flask-WTF)
- Sanitize user inputs

## 🤝 Contributing

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/AmazingFeature`)
3. Commit changes (`git commit -m 'Add AmazingFeature'`)
4. Push to branch (`git push origin feature/AmazingFeature`)
5. Open a Pull Request

## 📝 License

This project is licensed under the MIT License.

## 👨‍💻 Author

**Hafiz Muhammad Shah**
- Email: hafizmuhammadshah11@gmail.com
- Phone: 0345 0976304

## 🙏 Acknowledgments

- Groq for fast LLM inference
- Cartesia for text-to-speech
- LangChain & LangGraph for agent framework
- Stripe for payment processing
