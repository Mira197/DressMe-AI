"""BO2 — Phase 5.2: Search Footwear Candidates in ZooClaw and H&M."""
import os
import sys
import glob
import re
from collections import Counter
import pyarrow.parquet as pq
from dotenv import load_dotenv

load_dotenv(".env.bo2")
load_dotenv(".env")

def search_hm_parquet_shoes():
    base = r"C:\Users\PC\.cache\huggingface\hub\datasets--dinhlnd1610--HM-Personalized-Fashion-Recommendations"
    pq_files = glob.glob(base + "/**/*.parquet", recursive=True)
    if not pq_files:
        print("No H&M parquet found in HF cache!")
        return []

    print(f"Reading H&M parquet from {pq_files[0]}...")
    tbl = pq.read_table(pq_files[0])
    df = tbl.to_pandas()
    print(f"Total H&M articles: {len(df)}")
    
    # Check product_group_name and product_type_name
    pg_counts = df['product_group_name'].value_counts()
    print("\nH&M product_group_name counts:")
    print(pg_counts)

    shoes_df = df[df['product_group_name'] == 'Shoes']
    print(f"\nTotal Shoes in H&M table: {len(shoes_df)}")
    print("\nH&M Shoes product_type_name distribution:")
    print(shoes_df['product_type_name'].value_counts())
    print("\nH&M Shoes index_group_name (gender / demographic):")
    print(shoes_df['index_group_name'].value_counts())
    print("\nH&M Shoes colour_group_name distribution:")
    print(shoes_df['colour_group_name'].value_counts().head(10))

    return shoes_df

if __name__ == "__main__":
    search_hm_parquet_shoes()

