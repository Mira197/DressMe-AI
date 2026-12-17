import pyarrow.parquet as pq
import re

shard_path = r"C:\Users\PC\.cache\huggingface\hub\datasets--tomytjandra--h-and-m-fashion-caption\snapshots\2083a7e30878af2993632b2fc3565ed4a2159534\data\train-00000-of-00016.parquet"
tbl = pq.read_table(shard_path)
df_cap = tbl.to_pandas()

hm_art_path = r"C:\Users\PC\.cache\huggingface\hub\datasets--dinhlnd1610--HM-Personalized-Fashion-Recommendations\snapshots\c335faf3386d3c760997c37ba4cc1b0d90265c1f\articles\train-00000-of-00001.parquet"
df_art = pq.read_table(hm_art_path).to_pandas()

print("Sample caption text from shard 0:")
for t in df_cap['text'].head(10):
    print(" CAP:", t)

print("\nSample H&M Shoes in articles table:")
shoes_df = df_art[df_art['product_group_name'] == 'Shoes']
for _, r in shoes_df.head(10).iterrows():
    aid = r['article_id']
    pt = r['product_type_name']
    col = r['colour_group_name']
    desc = r['detail_desc']
    print(f" ART: aid={aid} | {pt} | {col} | {desc}")

