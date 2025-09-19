import os, sqlite3, random, re
from datetime import datetime, timedelta
import streamlit as st
import pandas as pd
import openai
from dotenv import load_dotenv

# -------------------------
# CONFIG
# -------------------------
DB = "data.db"
load_dotenv()
openai.api_key = os.getenv("OPENAI_API_KEY")

# -------------------------
# DATABASE SETUP
# -------------------------
def init_db():
    schema = """
    DROP TABLE IF EXISTS customers;
    DROP TABLE IF EXISTS products;
    DROP TABLE IF EXISTS orders;
    DROP TABLE IF EXISTS sales;

    CREATE TABLE customers(
        customer_id INTEGER PRIMARY KEY,
        name TEXT, email TEXT, city TEXT, signup_date TEXT
    );
    CREATE TABLE products(
        product_id INTEGER PRIMARY KEY,
        name TEXT, category TEXT, price REAL, stock INTEGER
    );
    CREATE TABLE orders(
        order_id INTEGER PRIMARY KEY,
        order_date TEXT, customer_id INTEGER,
        product_id INTEGER, quantity INTEGER
    );
    CREATE TABLE sales(
        sale_id INTEGER PRIMARY KEY,
        order_id INTEGER, revenue REAL, profit REAL
    );
    """
    conn = sqlite3.connect(DB)
    conn.executescript(schema)
    cur = conn.cursor()

    # customers
    for i in range(1, 11):
        cur.execute("INSERT INTO customers VALUES (?,?,?,?,?)",
            (i, f"Customer {i}", f"cust{i}@mail.com",
             random.choice(["Chennai","Mumbai","Delhi"]),
             "2024-01-01"))

    # products
    for i in range(1, 6):
        cur.execute("INSERT INTO products VALUES (?,?,?,?,?)",
            (i, f"Product {i}", random.choice(["Electronics","Books"]),
             random.randint(100,2000), 100))

    # orders + sales
    order_id = 1
    for _ in range(50):
        cust = random.randint(1,10)
        prod = random.randint(1,5)
        qty = random.randint(1,5)
        date = (datetime(2024,1,1)+timedelta(days=random.randint(0,300))).strftime("%Y-%m-%d")
        cur.execute("INSERT INTO orders VALUES (?,?,?,?,?)",
            (order_id,date,cust,prod,qty))
        price = cur.execute("SELECT price FROM products WHERE product_id=?",(prod,)).fetchone()[0]
        revenue = price*qty
        profit = round(revenue*0.2,2)
        cur.execute("INSERT INTO sales(order_id,revenue,profit) VALUES (?,?,?)",
            (order_id,revenue,profit))
        order_id+=1

    conn.commit()
    conn.close()

if not os.path.exists(DB):
    init_db()

# -------------------------
# SQL SAFETY
# -------------------------
def safe_sql(sql:str)->bool:
    sql_up = sql.upper()
    return sql_up.startswith("SELECT") and not any(w in sql_up for w in
        ["DROP","DELETE","UPDATE","INSERT","ALTER","PRAGMA"])

# -------------------------
# STREAMLIT UI
# -------------------------
st.title("🧠 Natural Language → SQL Dashboard")

question = st.text_area("Ask a business question", "Top 5 customers by revenue")

if st.button("Run Query"):
    prompt = f"""
    Convert the question into a single SQLite SELECT query.

    Tables:
    customers(customer_id,name,email,city,signup_date)
    products(product_id,name,category,price,stock)
    orders(order_id,order_date,customer_id,product_id,quantity)
    sales(sale_id,order_id,revenue,profit)

    Question: {question}
    SQL:
    """
    try:
        resp = openai.ChatCompletion.create(
            model="gpt-3.5-turbo",
            messages=[{"role":"system","content":"You only output SQL."},
                      {"role":"user","content":prompt}],
            temperature=0,
        )
        sql = resp.choices[0].message.content.strip()
        sql = re.sub(r"```sql|```","",sql).strip()
    except Exception as e:
        st.error(f"LLM error: {e}")
        st.stop()

    if not safe_sql(sql):
        st.error(f"Unsafe SQL generated: {sql}")
        st.stop()

    st.subheader("Generated SQL")
    st.code(sql, language="sql")

    try:
        conn = sqlite3.connect(DB)
        df = pd.read_sql_query(sql, conn)
        conn.close()
    except Exception as e:
        st.error(f"SQL execution error: {e}")
        st.stop()

    if df.empty:
        st.warning("No results.")
    else:
        st.subheader("Results")
        st.dataframe(df)

        # Simple chart if numeric data
        for col in df.columns:
            if pd.api.types.is_numeric_dtype(df[col]):
                st.bar_chart(df.set_index(df.columns[0])[col])
                break