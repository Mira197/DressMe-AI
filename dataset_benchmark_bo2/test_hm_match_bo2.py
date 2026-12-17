import pyarrow.parquet as pq, glob
from datasets import load_dataset

base = r'C:\Users\PC\.cache\huggingface\hub\datasets--dinhlnd1610--HM-Personalized-Fashion-Recommendations'
pq_files = glob.glob(base + '/**/*.parquet', recursive=True)
df = pq.read_table(pq_files[0]).to_pandas()

# Prebuild text key in df
# e.g. graphical_appearance_name + ' ' + colour_group_name + ' ' + detail_desc.lower()
def make_key(r):
    ga = str(r.get('graphical_appearance_name', '') or '').strip().lower()
    col = str(r.get('colour_group_name', '') or '').strip().lower()
    desc = str(r.get('detail_desc', '') or '').strip().lower().rstrip('.')
    return f"{ga} {col} {desc}"

df['caption_key'] = df.apply(make_key, axis=1)
print(f"Total rows in df: {len(df)}")
print("Sample caption keys:")
for k in df['caption_key'].head(5):
    print(" ", repr(k))

# Now stream 5 items from tomytjandra and check if caption_key matches
ds = load_dataset('tomytjandra/h-and-m-fashion-caption', split='train', streaming=True)
print("\nChecking first 10 items from tomytjandra:")
for i, item in enumerate(ds):
    if i >= 10: break
    txt = item.get('text', '').strip().lower()
    matches = df[df['caption_key'] == txt]
    if len(matches) > 0:
        row = matches.iloc[0]
        print(f"[{i}] MATCH: {row['article_id']} | {row['prod_name']} | {row['product_group_name']} | {row['product_type_name']}")
    else:
        # try partial match on detail_desc
        print(f"[{i}] NO EXACT MATCH: {repr(txt[:60])}")

