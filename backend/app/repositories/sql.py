"""Validated SQL identifiers, literals and aware UTC timestamps."""
import re
from datetime import datetime,timezone


def ident(value):
    if not re.fullmatch('[a-z][a-z0-9_]*',value):
        raise ValueError('Invalid Gold SQL identifier')
    return value


def literal(value):
    return "'"+str(value).replace("'","''")+"'"


def instant(value):
    if isinstance(value,datetime):
        dt=value
    else:
        dt=datetime.fromisoformat(str(value).replace(' UTC','+00:00').replace('Z','+00:00'))
    if dt.tzinfo is None:
        raise ValueError('UTC offset required')
    return dt.astimezone(timezone.utc)


def timestamp(value):
    return 'TIMESTAMP '+literal(instant(value).strftime('%Y-%m-%d %H:%M:%S.%f')+' UTC')
