# SkillSwap

**A free skill-exchange platform where students teach and learn from each other. No payments, just people helping people.**

SkillSwap lets students list the skills they can teach and the skills they want to learn, find other students with live search, and propose one-to-one skill swaps. Once a swap is accepted, the two students can chat, mark the swap as completed, and leave a star review. An admin panel lets administrators monitor the platform and moderate users and content.

---

## Features

### Students
- Register and log in with a secure account
- Profile with college and bio
- Add and delete skills they can **teach** and skills they want to **learn**
- **Explore** page with live search and category filter
- Send a swap request: offer one of your skills in exchange for one of theirs
- Accept, reject, or mark a swap as completed
- In-swap messaging (chat updates automatically)
- 1 to 5 star reviews after a swap is completed, with an average rating on each profile

### Admin
- Platform statistics: total students, total skills, active swaps, completed swaps
- User management: suspend, re-activate, or delete student accounts
- Skill moderation: delete inappropriate skills
- Monitor all swap requests
- Searchable tables for users, skills, and swaps

### Security
- Passwords hashed with `werkzeug.security`
- Flask sessions with HttpOnly, SameSite cookies
- Role-based access control (`student` vs `admin`)
- Parameterized SQL queries (`%s`) everywhere to prevent SQL injection
- CSRF protection on every POST request
- Suspended accounts are blocked at login and mid-session
- Output escaped in templates and inserted with `textContent` in JavaScript to prevent XSS

---

## Tech Stack

| Layer | Technology |
|---|---|
| Frontend | HTML5, CSS3 (Flexbox/Grid), Vanilla JavaScript (ES6+, Fetch API) |
| Backend | Python 3, Flask |
| Database | MySQL 8, `mysql-connector-python` |
| Security | Werkzeug password hashing, Flask sessions, CSRF tokens |

---

## Project Structure

```
skillswap/
├── app.py              # Flask application (routes, auth, admin, APIs)
├── db_config.py        # MySQL connection settings
├── schema.sql          # Database schema (5 tables)
├── requirements.txt    # Python dependencies
├── templates/
│   ├── base.html
│   ├── index.html
│   ├── login.html
│   ├── register.html
│   ├── dashboard.html
│   ├── explore.html
│   └── admin.html
└── static/
    ├── css/style.css
    └── js/main.js
```

---

## Database Tables

| Table | Purpose |
|---|---|
| `users` | Accounts with role (`student`/`admin`) and status (`active`/`suspended`) |
| `skills` | Skills a user can teach or wants to learn |
| `swap_requests` | Swap proposals between two students |
| `messages` | Chat messages inside a swap |
| `reviews` | Star ratings and comments after a completed swap |

---

## Getting Started (Windows)

### Prerequisites
- Python 3.10 to 3.12
- MySQL 8.0.16 or newer

### 1. Clone the repository
```bat
git clone https://github.com/YOUR-USERNAME/skillswap.git
cd skillswap
```

### 2. Create the database
```bat
"C:\Program Files\MySQL\MySQL Server 8.0\bin\mysql.exe" -u root -p < schema.sql
```

### 3. Create a virtual environment and install dependencies
```bat
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

### 4. Set your MySQL password
```bat
set "DB_PASSWORD=your_mysql_password"
```
Optional environment variables: `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_NAME`, `SECRET_KEY`, `FLASK_DEBUG`.

### 5. Run the app
```bat
python app.py
```
Open **http://127.0.0.1:5000** in your browser.

### Linux / macOS
Use `python3 -m venv venv`, `source venv/bin/activate`, `export DB_PASSWORD=your_mysql_password`, and `mysql -u root -p < schema.sql`.

---

## Default Admin Account

An admin account is created automatically on first startup:

| Email | Password |
|---|---|
| `admin@skillswap.com` | `Admin@123` |

> **Change this password before deploying anywhere public.**

---

## How to Test

1. Register two students (for example Alice and Bob) in two different browsers.
2. Each adds skills to teach and learn.
3. Alice searches on **Explore** and sends Bob a swap request.
4. Bob accepts, then both exchange messages.
5. Either student marks the swap as completed, and both leave a review.
6. Log in as the admin at `/login` to view stats, suspend users, and moderate skills.

---

## Main Routes

| Route | Access | Description |
|---|---|---|
| `/` | Public | Landing page |
| `/register`, `/login`, `/logout` | Public | Authentication |
| `/dashboard` | Student | Profile, skills, swaps, reviews |
| `/explore` | Student | Search students and request swaps |
| `/api/explore` | Student | JSON search endpoint |
| `/api/swaps/<id>/messages` | Student | Chat messages (JSON) |
| `/admin` | Admin | Admin panel |

---

## Deployment Notes

- Set a strong `SECRET_KEY` environment variable in production.
- Do not commit `.secret_key` or real database passwords.
- Run behind a production server (for example Gunicorn or Waitress) with HTTPS instead of `python app.py`.
- Set `SESSION_COOKIE_SECURE=True` when serving over HTTPS.

---

## Future Ideas

- Email notifications for swap requests
- Profile photos
- Skill matching suggestions
- Real-time chat with WebSockets

---

## License

This project is released under the MIT License. Add a `LICENSE` file if you want to publish it under that license.
