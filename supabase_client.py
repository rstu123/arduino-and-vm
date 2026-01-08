import os
from supabase import create_client, Client
from dotenv import load_dotenv

load_dotenv()

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")

if not SUPABASE_URL or not SUPABASE_KEY:
    raise ValueError("Missing Supabase credentials in .env")

# Create admin client (bypasses RLS)
# Use service_role key to bypass Row Level Security
supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)

def get_supabase():
    return supabase
    
def reconnect_supabase():
    """
    Force reconnect to Supabase (call on connection error)
    """
    global supabase
    supabase = create_client(SUPABASE_URL, SUPABASE_KEY)
    print("[SUPABASE] Reconnected")
    return supabase