import requests

book_data = {
    "title": "Mathematics 101",
    "author": "John Doe",
    "isbn": "1234567890",
    "category": "Education",
    "location": "Shelf B2"
}

response = requests.post("http://127.0.0.1:8000/books", json=book_data)
print(response.json())
