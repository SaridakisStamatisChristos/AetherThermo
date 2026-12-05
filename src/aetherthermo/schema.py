"""Runtime validation uses the same published JSON schemas."""
import json
from functools import lru_cache
from importlib.resources import files
from jsonschema import Draft202012Validator
from .contracts import DomainError
@lru_cache(maxsize=8)
def validator(name):
    schema=json.loads(files("aetherthermo").joinpath("schemas/"+name+"-v1.json").read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)
def validate(name,data):
    errors=sorted(validator(name).iter_errors(data),key=lambda e:str(e.path))
    if errors:
        err=errors[0]
        raise DomainError("schema "+name+" "+"/".join(map(str,err.path))+": "+err.message[:200])
    return data
