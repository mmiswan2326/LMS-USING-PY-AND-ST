import sqlite3
from dataclasses import dataclass
from typing import List, Optional
import streamlit as st
import datetime

DB_PATH = "library.db"

# --------- Data classes ---------
@dataclass
class Book:
    isbn: str
    title: str
    author: str
    year: int
    total_copies: int


# --------- Library (DB) ---------
class Library:
    def __init__(self, db_path: str = DB_PATH):
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self._create_tables()

    def _create_tables(self):
        cur = self.conn.cursor()
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS books (
                isbn TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                author TEXT,
                year INTEGER,
                total_copies INTEGER NOT NULL,
                available_copies INTEGER NOT NULL
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS issued (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                isbn TEXT NOT NULL,
                member_name TEXT NOT NULL,
                issue_date TEXT NOT NULL,
                return_date TEXT,
                FOREIGN KEY (isbn) REFERENCES books(isbn)
            )
            """
        )
        self.conn.commit()

    # Book operations
    def add_book(self, book: Book):
        cur = self.conn.cursor()
        try:
            cur.execute(
                "INSERT INTO books (isbn, title, author, year, total_copies, available_copies) VALUES (?, ?, ?, ?, ?, ?)",
                (book.isbn, book.title, book.author, book.year, book.total_copies, book.total_copies),
            )
            self.conn.commit()
            return True
        except sqlite3.IntegrityError:
            return False

    def remove_book(self, isbn: str):
        cur = self.conn.cursor()
        cur.execute("DELETE FROM books WHERE isbn = ?", (isbn,))
        self.conn.commit()
        return cur.rowcount

    def update_book_copies(self, isbn: str, new_total: int):
        cur = self.conn.cursor()
        # calculate new available based on difference
        cur.execute("SELECT total_copies, available_copies FROM books WHERE isbn = ?", (isbn,))
        row = cur.fetchone()
        if not row:
            return False
        old_total, available = row
        diff = new_total - old_total
        new_available = max(0, available + diff)
        cur.execute(
            "UPDATE books SET total_copies = ?, available_copies = ? WHERE isbn = ?",
            (new_total, new_available, isbn),
        )
        self.conn.commit()
        return True

    def list_books(self):
        cur = self.conn.cursor()
        cur.execute("SELECT * FROM books")
        rows = cur.fetchall()
        return rows

    def search_books(self, query: str):
        cur = self.conn.cursor()
        pattern = f"%{query}%"
        cur.execute("SELECT * FROM books WHERE isbn LIKE ? OR title LIKE ? OR author LIKE ?", (pattern, pattern, pattern))
        return cur.fetchall()

    # Issue / return
    def issue_book(self, isbn: str, member_name: str) -> (bool, str):
        cur = self.conn.cursor()
        cur.execute("SELECT available_copies FROM books WHERE isbn = ?", (isbn,))
        row = cur.fetchone()
        if not row:
            return False, "Book not found"
        available = row[0]
        if available <= 0:
            return False, "No copies available"
        issue_date = datetime.date.today().isoformat()
        cur.execute(
            "INSERT INTO issued (isbn, member_name, issue_date) VALUES (?, ?, ?)",
            (isbn, member_name, issue_date),
        )
        cur.execute(
            "UPDATE books SET available_copies = available_copies - 1 WHERE isbn = ?",
            (isbn,),
        )
        self.conn.commit()
        return True, "Issued successfully"

    def return_book(self, issue_id: int) -> (bool, str):
        cur = self.conn.cursor()
        # check issue record
        cur.execute("SELECT isbn, return_date FROM issued WHERE id = ?", (issue_id,))
        row = cur.fetchone()
        if not row:
            return False, "Issue record not found"
        isbn, return_date = row
        if return_date is not None:
            return False, "Already returned"
        ret_date = datetime.date.today().isoformat()
        cur.execute("UPDATE issued SET return_date = ? WHERE id = ?", (ret_date, issue_id))
        cur.execute("UPDATE books SET available_copies = available_copies + 1 WHERE isbn = ?", (isbn,))
        self.conn.commit()
        return True, "Returned successfully"

    def list_issued(self):
        cur = self.conn.cursor()
        cur.execute("SELECT * FROM issued")
        return cur.fetchall()


# --------- Streamlit UI ---------

lib = Library()

st.set_page_config(page_title="Library Management", layout="wide")
st.title("Library Management System (Streamlit)")

with st.sidebar:
    st.header("Quick Actions")
    choice = st.radio("Go to", ["View Books", "Add Book", "Search", "Issue/Return", "Reports"])

# View Books
if choice == "View Books":
    st.header("All books in library")

    books = lib.list_books()   # list of tuples
    st.write(books)            # display data

    with st.expander("Select and remove a book"):
        isbn_to_remove = st.text_input("ISBN to remove")

        if st.button("Remove"):
            if isbn_to_remove.strip():
                removed = lib.remove_book(isbn_to_remove.strip())

                if removed:
                    st.success("Book removed")
                else:
                    st.error("No book found with that ISBN")
            else:
                st.error("Enter an ISBN")


# Add Book
elif choice == "Add Book":
    st.header("Add a new book")
    with st.form("add_book_form"):
        isbn = st.text_input("ISBN (unique)")
        title = st.text_input("Title")
        author = st.text_input("Author")
        year = st.number_input("Year", min_value=1000, max_value=2100, value=2023)
        copies = st.number_input("Total copies", min_value=1, max_value=1000, value=1)
        submitted = st.form_submit_button("Add Book")
        if submitted:
            if not isbn or not title:
                st.error("ISBN and Title are required")
            else:
                book = Book(isbn=isbn.strip(), title=title.strip(), author=author.strip(), year=int(year), total_copies=int(copies))
                ok = lib.add_book(book)
                if ok:
                    st.success("Book added")
                else:
                    st.error("A book with that ISBN already exists")

# Search
elif choice == "Search":
    st.header("Search books")
    q = st.text_input("Search by ISBN / Title / Author")
    if q:
        res = lib.search_books(q)
        st.dataframe(res)

# Issue / Return
elif choice == "Issue/Return":
    st.header("Issue a book")
    with st.form("issue_form"):
        isbn_i = st.text_input("ISBN to issue")
        member = st.text_input("Member name")
        issue_submit = st.form_submit_button("Issue")

        if issue_submit:
            if not isbn_i or not member:
                st.error("Provide ISBN and member name")
            else:
                ok, msg = lib.issue_book(isbn_i.strip(), member.strip())
                if ok:
                    st.success(msg)
                else:
                    st.error(msg)

    st.markdown("---")
    st.header("Return a book")

    issued = lib.list_issued()

    if issued:
        st.write(issued)

        with st.form("return_form"):
            issue_id = st.number_input("Issue record id", min_value=1)
            return_submit = st.form_submit_button("Return")

            if return_submit:
                ok, msg = lib.return_book(int(issue_id))
                if ok:
                    st.success(msg)
                else:
                    st.error(msg)

    else:
        st.info("No issued records yet")


# Reports
elif choice == "Reports":
    st.header("Reports & Stats")
    books_df = lib.list_books()     # list of tuples
    issued_df = lib.list_issued()   # list of tuples

    col1, col2 = st.columns(2)
    with col1:
        st.metric("Total distinct books", len(books_df))
        st.metric("Total issued records", len(issued_df))

    with col2:
        # books_df tuple structure:
        # (isbn, title, author, year, total_copies, available_copies)
        total_copies = sum([row[4] for row in books_df]) if books_df else 0
        available = sum([row[5] for row in books_df]) if books_df else 0

        st.metric("Total copies (all books)", total_copies)
        st.metric("Available copies", available)

    st.subheader("Issued records")

    # Display records without pandas
    if issued_df:
        st.write(issued_df)
    else:
        st.info("No issued records yet.")

st.markdown("---")
st.caption("Save this file as app.py and run: streamlit run app.py")
