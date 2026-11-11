"""Named-column compatibility; additive migrations may change physical order."""

def compare_columns(actual, expected):
    actual, expected = list(actual), list(expected)
    a, e = dict(actual), dict(expected)
    differences = {}
    if a.keys()-e.keys():differences['extra_columns']=sorted(a.keys()-e.keys())
    if e.keys()-a.keys():differences['missing_columns']=sorted(e.keys()-a.keys())
    types={k:dict(actual=a[k],expected=e[k]) for k in a.keys()&e.keys() if a[k]!=e[k]}
    if types:differences['types']=types
    return dict(differences=differences,column_order_differs=not differences and actual!=expected)


def inspect_schema(spark, prefix, ddl):
    import re,json
    from pyspark.sql.types import StructType
    definitions={name:StructType.fromJson(json.loads(spark._jsparkSession.sessionState().sqlParser().parseTableSchema(columns).json()))
                 for name,columns in re.findall(r'CREATE TABLE IF NOT EXISTS nessie\.\{\{schema\}\}\.(\w+)\s*\((.*?)\)\s*USING iceberg',ddl,re.S)}
    differences,orders={},[]
    for name,expected in definitions.items():
        if not spark.catalog.tableExists(prefix+name):differences[name]='missing';continue
        actual=spark.table(prefix+name).schema
        compared=compare_columns([(f.name,f.dataType.simpleString()) for f in actual],[(f.name,f.dataType.simpleString()) for f in expected])
        if compared['differences']:differences[name]=compared['differences']
        if compared['column_order_differs']:orders.append(name)
    return dict(table_definitions=len(definitions),differences=differences,compatible_column_order_differences=orders)
