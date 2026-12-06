# CoffeeScout

AI-Powered Coffee Shop Finder with Personalized Recommendations and Chatbot.

## Requirements
- Python 3.10+
- MySQL through XAMPP
- VS Code

## Setup (Windows PowerShell)
1. Open this folder in VS Code.
2. Create and activate a virtual environment:
   ```powershell
   py -m venv venv
   .\venv\Scripts\Activate.ps1
   ```
3. Install dependencies:
   ```powershell
   pip install -r requirements.txt
   ```
4. Copy `.env.example` to `.env` and set a strong `SECRET_KEY`.
5. Start Apache-independent MySQL from the XAMPP Control Panel.
6. Import `database/schema.sql` using phpMyAdmin or MySQL CLI.
7. Run the application:
   ```powershell
   python app.py
   ```
8. Open http://127.0.0.1:5000

## Initial routes
- `/` - starter landing page
- `/health` - application health check

## Important
- Never commit `.env` or API keys.
- The Tailwind Play CDN is used for this development starter. For production, compile Tailwind CSS locally.
- Authentication, shop discovery, chatbot and recommendations are added in subsequent phases.
