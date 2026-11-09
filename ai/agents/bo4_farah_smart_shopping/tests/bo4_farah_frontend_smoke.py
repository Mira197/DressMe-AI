"""Compatibility CLI for the expanded local BO4 browser regression matrix.

The maintained harness covers product integrity, real images, budgets, outfits,
Polyvore, failure recovery and screenshots. It never calls Groq or deletes data.
"""
from .bo4_farah_product_browser import main


if __name__ == '__main__':
    main()
