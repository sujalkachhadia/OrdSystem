import os
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel
from typing import Optional, List
from supabase import create_client, Client
import json
import jwt
from datetime import datetime, timedelta

# ---------------------------
# Load environment variables
# ---------------------------
load_dotenv()

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")
JWT_SECRET = os.getenv("JWT_SECRET", "defaultsecret")
JWT_ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")

if not SUPABASE_URL or not SUPABASE_KEY:
    raise ValueError("Missing Supabase configuration in .env file")

# ---------------------------
# Supabase setup
# ---------------------------
supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)

# ---------------------------
# FastAPI app
# ---------------------------
app = FastAPI(title="Order Management API with Swagger JWT")

# ---------------------------
# Security scheme
# ---------------------------
bearer_scheme = HTTPBearer()

def verify_jwt_token(credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme)):
    """
    Verify JWT token using HTTPBearer
    """
    token = credentials.credentials  # Extract token from "Bearer <token>"
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        return payload
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid token")

# ---------------------------
# Models
# ---------------------------
class Product(BaseModel):
    name: str
    price: float

class OrderCreate(BaseModel):
    order_id: int
    custom_id: int
    customer_name: str
    products: List[Product]

class OrderUpdate(BaseModel):
    customer_name: Optional[str] = None
    products: Optional[List[Product]] = None

class LoginRequest(BaseModel):
    username: str
    password: str

# ---------------------------
# Helper
# ---------------------------
def parse_supabase_record(record):
    fields = record
    try:
        products_json = fields.get("products", "[]")
        fields["products"] = json.loads(products_json)
    except (json.JSONDecodeError, TypeError):
        fields["products"] = []
    
    # --- FIX: Changed 'id' to 'order_id' ---
    return {"record_id": record['order_id'], "data": fields}

# ---------------------------
# JWT Utility
# ---------------------------
def create_jwt_token(data: dict, expires_in_minutes: int = 60):
    payload = data.copy()
    payload["exp"] = datetime.utcnow() + timedelta(minutes=expires_in_minutes)
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)

# ---------------------------
# Routes
# ---------------------------
@app.get("/")
def home():
    return {"message": "Welcome to Order Management API with JWT and Swagger!"}

# ---------------------------
# Login
# ---------------------------
@app.post("/login")
def login(user: LoginRequest):
    if user.username == "sujal" and user.password == "SK2113":
        token = create_jwt_token({"username": user.username})
        return {"access_token": token, "token_type": "Bearer"}
    raise HTTPException(status_code=401, detail="Invalid username or password")

# ---------------------------
# Public route (optional)
# ---------------------------
@app.get("/orders/")
def get_all_orders(limit: int = 10):
    response = supabase.table('orders').select('*').limit(limit).execute()
    if not response.data:
        raise HTTPException(status_code=404, detail="No orders found")
    return [parse_supabase_record(record) for record in response.data]

# ---------------------------
# Protected routes
# ---------------------------
@app.get("/orders/by_customer/{custom_id}")
def get_orders_by_customer(custom_id: int, user=Depends(verify_jwt_token)):
    response = supabase.table('orders').select('*').eq('custom_id', custom_id).execute()
    if not response.data:
        raise HTTPException(status_code=404, detail=f"No orders found for custom_id {custom_id}")
    return [parse_supabase_record(record) for record in response.data]

@app.post("/orders/")
def create_order(order: OrderCreate, user=Depends(verify_jwt_token)):
    # --- FIX: Changed select('id') to select('order_id') ---
    response = supabase.table('orders').select('order_id').eq('order_id', order.order_id).execute()
    if response.data:
        raise HTTPException(status_code=409, detail=f"Order with order_id {order.order_id} already exists.")
    
    products_json_string = json.dumps([p.dict() for p in order.products])
    record_data = {
        "order_id": order.order_id,
        "custom_id": order.custom_id,
        "customer_name": order.customer_name,
        "products": products_json_string
    }

    try:
        response = supabase.table('orders').insert(record_data).execute()
        if response.data:
            return {
                "message": "Order created successfully!",
                # --- FIX: Changed 'id' to 'order_id' ---
                "record_id": response.data[0]['order_id'],
                "data": parse_supabase_record(response.data[0])["data"]
            }
        else:
            raise HTTPException(status_code=500, detail="Failed to create order in Supabase.")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to create order: {e}")

@app.put("/customers/{custom_id}/orders/{order_id}")
def update_order(custom_id: int, order_id: int, order: OrderUpdate, user=Depends(verify_jwt_token)):
    
    update_data = {}
    
    if order.customer_name is not None and order.customer_name.strip() != "":
        update_data["customer_name"] = order.customer_name
    if order.products is not None and len(order.products) > 0:
        update_data["products"] = json.dumps([p.dict() for p in order.products])

    if not update_data:
        raise HTTPException(status_code=400, detail="No valid fields to update")

    try:
        # --- FIX: Updated filter to use 'custom_id' and 'order_id' instead of 'id' ---
        update_response = supabase.table('orders').update(update_data)\
                                .eq('custom_id', custom_id)\
                                .eq('order_id', order_id)\
                                .execute()
        
        if not update_response.data:
             raise HTTPException(status_code=404, detail=f"No order found with order_id {order_id} for customer_id {custom_id}")
             
        return {
            "message": "Order updated successfully!",
            # --- FIX: Changed 'id' to 'order_id' ---
            "record_id": update_response.data[0]['order_id'],
            "data": parse_supabase_record(update_response.data[0])["data"]
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to update order: {e}")

@app.delete("/customers/{custom_id}/orders/{order_id}")
def delete_order(custom_id: int, order_id: int, user=Depends(verify_jwt_token)):
    
    try:
        # --- FIX: Updated filter to use 'custom_id' and 'order_id' instead of 'id' ---
        delete_response = supabase.table('orders').delete()\
                                .eq('custom_id', custom_id)\
                                .eq('order_id', order_id)\
                                .execute()
        
        if not delete_response.data:
            raise HTTPException(status_code=404, detail=f"No order found with order_id {order_id} for customer_id {custom_id} or already deleted")
            
        return {"message": f"Order with order_id {order_id} for customer_id {custom_id} deleted successfully"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to delete order: {e}")