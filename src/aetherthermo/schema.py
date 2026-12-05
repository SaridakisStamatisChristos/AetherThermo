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
    from .contracts import canonical
    try:canonical(data)
    except (ValueError,TypeError,OverflowError,RecursionError) as exc:raise DomainError('noncanonical schema payload') from exc
    errors=list(validator(name).iter_errors(data))
    if errors:
        def leaves(err):
            return [leaf for child in err.context for leaf in leaves(child)] if err.context else [err]
        err=max((leaf for error in errors for leaf in leaves(error)),key=lambda e:len(e.absolute_path))
        raise DomainError("schema "+name+" "+"/".join(map(str,err.absolute_path))+": "+err.message[:200])
    return data
