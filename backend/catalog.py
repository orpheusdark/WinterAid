"""Countable donation categories. These are item types, never sample inventory."""
BASE_CATEGORIES=[
    {'id':'BLANKET','name':'Blankets','group':'Bedding','unit':'items'},
    {'id':'JACKET','name':'Jackets','group':'Clothing','unit':'items'},
    {'id':'SWEATER','name':'Sweaters','group':'Clothing','unit':'items'},
    {'id':'SOCK_PAIR','name':'Socks','group':'Clothing','unit':'pairs'},
]

def categories(rows):
    result={c['id']:{**c,'active':True} for c in BASE_CATEGORIES}
    result.update({v['id']:v for k,v in rows.items() if k.startswith('CATEGORY#')})
    return sorted(result.values(),key=lambda c:(c['group'],c['name']))

def allowed_sku(rows,sku):return any(c['id']==sku and c.get('active',True) for c in categories(rows))
