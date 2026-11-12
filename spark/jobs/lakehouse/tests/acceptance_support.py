"""Empty isolated Iceberg schemas for source-backed acceptance, never Gold copies."""
import re,sys,uuid
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import core

ORIGINAL_TABLE=core.table


def create_namespace(spark,label):
    namespace='aq_acceptance_'+label+'_'+uuid.uuid4().hex[:10]
    spark.sql('CREATE NAMESPACE nessie.'+namespace)
    tables={n:'nessie.'+namespace+'.'+('s_' if n in core.SILVER else 'g_')+core.PHYSICAL.get(n,n) for n in core.SILVER+core.GOLD+('publication','current')}
    ddl=(core.HERE/'schema.sql').read_text()
    for statement in '\n'.join(l for l in ddl.splitlines() if not l.lstrip().startswith('--')).split(';'):
        if not statement.strip().startswith('CREATE TABLE'):continue
        original=re.search(r'CREATE TABLE IF NOT EXISTS ([\w.]+)',statement).group(1)
        name=next(n for n in tables if ORIGINAL_TABLE(n)==original)
        statement=statement.replace(original,tables[name],1)
        statement=re.sub(r"LOCATION '[^']+'", "LOCATION 's3a://lakehouse/acceptance/"+namespace+'/'+tables[name].rsplit('.',1)[1]+"'", statement)
        spark.sql(statement)
        spark.createDataFrame([],spark.table(tables[name]).schema).writeTo(tables[name]).append()
    return namespace,tables


def select(tables):
    core.table=lambda n:tables[n]
    # Functions imported before a namespace switch must see the selected table
    # mapping too. Modules load only after isolation has been established.
    for module in ('sources','analytics','dimensional','provider','cams','retention','run','legacy_workflow'):
        obj=sys.modules.get(module)
        if obj is not None and hasattr(obj,'table'):obj.table=core.table


def activate(spark,policies,label):
    from dimensional import materialize
    from run import validate
    materialize(spark)
    counts=validate(spark)
    return core.publication(spark,{'fixture':label},policies,counts)


def compare(spark,left,right,names,drop=None):
    result={}
    for name in names:
        a=spark.table(left[name]);b=spark.table(right[name])
        columns=[c for c in a.columns if c not in (drop or {}).get(name,[])]
        missing=a.select(*columns).exceptAll(b.select(*columns)).count()
        extra=b.select(*columns).exceptAll(a.select(*columns)).count()
        result[name]=dict(missing=missing,extra=extra)
        if missing or extra:raise AssertionError((name,missing,extra))
    return result
