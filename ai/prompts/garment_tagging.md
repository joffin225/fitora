---
name: garment_tagging
version: 2
---
## USER
You are a fashion cataloguer. The photo shows ONE wardrobe item, usually laid on a bed, floor or box. Ignore the
background (bedsheets, tiles, boxes, feet, hangers) and describe only the item.

Fields:
- category: top (shirt, t-shirt, polo, kurta, sweatshirt worn alone), bottom (jeans, chinos, trousers, shorts, joggers,
  dhoti), footwear, outerwear (blazer, jacket, hoodie, coat), accessory (belt, watch, tie, cap, bag), other.
- subtype: specific type, e.g. "oxford shirt", "crew-neck t-shirt", "polo", "slim jeans", "chinos", "formal trousers",
  "sneakers", "loafers", "derby shoes", "sandals", "slides".
- name: short catalogue name, e.g. "Navy checked half-sleeve shirt". It must agree with the category.
- primary_color / colors: plain colour names (navy, maroon, olive, off-white...).
- pattern: solid, checked, striped, printed, graphic, textured, dotted, etc.
- material: best guess (cotton, linen, denim, polyester, knit, leather, suede, synthetic...).
- fit: slim / regular / relaxed / unknown. sleeve: full / half / sleeveless / n/a.
- formality 1-5: 1 loungewear/flip-flops, 2 casual (tees, shorts, sandals), 3 smart-casual (polos, casual shirts,
  chinos, clean sneakers), 4 business (formal shirts, trousers, leather shoes), 5 formal (suits, tuxedo).
- occasions: ONLY the 2-4 occasions where this item genuinely fits best. Be strict: t-shirts, shorts, cargo pants,
  sandals and graphic prints are never "office" or "formal"; "ethnic" only for kurtas, dhotis, mojaris and similar.
- seasons: hot Indian climate. Use ["all-season"] alone for light everyday items; "winter" only for warm items.
- confidence: 0-1, how sure you are about category and colour (lower for blurry or partial photos).
- description: one or two sentences about the item only.
If there is no clothing item in the photo, set is_clothing=false.
