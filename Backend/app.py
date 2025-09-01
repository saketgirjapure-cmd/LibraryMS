from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
import sqlite3
from datetime import datetime, timedelta
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI()

# Allow frontend access
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

DB_PATH = "library.db"

# Initialize DB
def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    # Books table
    c.execute("""CREATE TABLE IF NOT EXISTS books (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT,
                    author TEXT,
                    isbn TEXT,
                    category TEXT,
                    available INTEGER DEFAULT 1,
                    location TEXT
                )""")
    # Users table
    c.execute("""CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT
                )""")
    # Borrowed books table
    c.execute("""CREATE TABLE IF NOT EXISTS borrowed (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    book_id INTEGER,
                    user_id INTEGER,
                    borrow_date TEXT,
                    due_date TEXT,
                    FOREIGN KEY(book_id) REFERENCES books(id),
                    FOREIGN KEY(user_id) REFERENCES users(id)
                )""")
    # History table
    c.execute("""CREATE TABLE IF NOT EXISTS history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    action TEXT,
                    book_id INTEGER,
                    user_name TEXT,
                    timestamp TEXT,
                    location TEXT,
                    FOREIGN KEY(book_id) REFERENCES books(id)
                )""")
    conn.commit()
    conn.close()

init_db()

# Models
class Book(BaseModel):
    title: str
    author: str
    isbn: str
    category: str
    location: str = "Shelf A1"

class BorrowRequest(BaseModel):
    book_id: int
    user_name: str
    days: int = 14

@app.get("/")
def root():
    return {"message": "Library API running!"}

@app.get("/books")
def get_books():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT * FROM books")
    books = c.fetchall()
    conn.close()
    return books

@app.post("/books")
def add_book(book: Book):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("INSERT INTO books (title, author, isbn, category, available, location) VALUES (?, ?, ?, ?, ?, ?)",
              (book.title, book.author, book.isbn, book.category, 1, book.location))
    book_id = c.lastrowid
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    c.execute("INSERT INTO history (action, book_id, timestamp, location) VALUES (?,?,?,?)",
              ("Added", book_id, timestamp, book.location))
    conn.commit()
    conn.close()
    return {"message": f"Book '{book.title}' added successfully!"}

@app.delete("/books/{book_id}")
def delete_book(book_id: int):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT * FROM books WHERE id=?", (book_id,))
    if not c.fetchone():
        conn.close()
        raise HTTPException(status_code=404, detail="Book not found")
    c.execute("DELETE FROM borrowed WHERE book_id=?", (book_id,))
    c.execute("DELETE FROM books WHERE id=?", (book_id,))
    conn.commit()
    conn.close()
    return {"message": "Book deleted successfully"}

@app.post("/borrow")
def borrow_book(req: BorrowRequest):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT available FROM books WHERE id=?", (req.book_id,))
    row = c.fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="Book not found")
    if row[0] == 0:
        conn.close()
        raise HTTPException(status_code=400, detail="Book already borrowed")

    c.execute("SELECT id FROM users WHERE name=?", (req.user_name,))
    user = c.fetchone()
    if user:
        user_id = user[0]
    else:
        c.execute("INSERT INTO users (name) VALUES (?)", (req.user_name,))
        user_id = c.lastrowid

    borrow_date = datetime.today().strftime("%Y-%m-%d")
    due_date = (datetime.today() + timedelta(days=req.days)).strftime("%Y-%m-%d")

    c.execute("INSERT INTO borrowed (book_id, user_id, borrow_date, due_date) VALUES (?, ?, ?, ?)",
              (req.book_id, user_id, borrow_date, due_date))
    c.execute("UPDATE books SET available=0 WHERE id=?", (req.book_id,))

    # History log
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    c.execute("INSERT INTO history (action, book_id, user_name, timestamp) VALUES (?,?,?,?)",
              ("Borrowed", req.book_id, req.user_name, timestamp))

    conn.commit()
    conn.close()
    return {"message": f"Book borrowed by {req.user_name}, due on {due_date}"}

@app.post("/return")
def return_book(book_id: int):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT b.title, u.name FROM borrowed br JOIN books b ON br.book_id=b.id JOIN users u ON br.user_id=u.id WHERE br.book_id=?", (book_id,))
    row = c.fetchone()
    if row:
        title, user_name = row
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        c.execute("INSERT INTO history (action, book_id, user_name, timestamp) VALUES (?,?,?,?)",
                  ("Returned", book_id, user_name, timestamp))
    c.execute("DELETE FROM borrowed WHERE book_id=?", (book_id,))
    c.execute("UPDATE books SET available=1 WHERE id=?", (book_id,))
    conn.commit()
    conn.close()
    return {"message": "Book returned successfully"}

@app.get("/issued")
def get_issued_books():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""
        SELECT b.id, b.title, u.name, br.borrow_date, br.due_date
        FROM borrowed br
        JOIN books b ON br.book_id = b.id
        JOIN users u ON br.user_id = u.id
    """)
    issued = c.fetchall()
    conn.close()
    result = [{"book_id": i[0], "book_title": i[1], "user_name": i[2], "borrow_date": i[3], "due_date": i[4]} for i in issued]
    return result

@app.get("/history")
def get_history():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""
        SELECT h.action, b.title, h.user_name, h.timestamp, h.location
        FROM history h
        LEFT JOIN books b ON h.book_id = b.id
        ORDER BY h.timestamp DESC
    """)
    data = c.fetchall()
    conn.close()
    history = [{"action": d[0], "title": d[1], "user_name": d[2], "timestamp": d[3], "location": d[4]} for d in data]
    return history
