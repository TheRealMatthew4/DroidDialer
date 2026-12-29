"""Phone numbers: comparing them and showing them."""
import locale, os, re

# places that share the +1 numbering plan
PLUS_ONE = {"US", "CA", "PR", "GU", "VI", "AS", "MP", "JM", "BS", "BB", "TT", "DO", "BM", "KY", "AG", "DM", "GD", "KN",
            "LC", "VC", "AI", "MS", "TC", "VG", "SX"}
# the emergency numbers every phone knows (3GPP TS 22.101); the SIM card may list more
EMERGENCY = {"112", "911", "999", "000", "08", "110", "118", "119"}

def plus_one():
    for name in ("LC_ALL", "LC_TELEPHONE", "LANG"):
        m = re.match(r"[a-z]{2,3}_([A-Z]{2})", os.environ.get(name, ""))
        if m:
            return m.group(1) in PLUS_ONE
    return False

def clean(number):
    """What may be dialled: digits, * and #, and a leading +."""
    n = re.sub(r"[^0-9+*#]", "", str(number))
    return n[:1] + n[1:].replace("+", "")

def key(number):
    """The same for every way of writing one number, as far as that can be told."""
    digits = re.sub(r"\D", "", number)
    if len(digits) == 11 and digits[0] == "1" and (plus_one() or number.strip().startswith("+")):
        return digits[1:]
    return digits or number

def same(a, b):
    """Do these reach the same phone? +44 20 7946 0123 and 020 7946 0123 do."""
    a, b = re.sub(r"\D", "", a or ""), re.sub(r"\D", "", b or "")
    if not a or not b:
        return False
    return a == b or (min(len(a), len(b)) >= 9 and a[-9:] == b[-9:])

def pretty(number):
    k = key(number)
    if len(k) == 10 and k.isdigit() and (plus_one() or re.fullmatch(r"\+1\d{10}", number)):
        return ("(%s) %s-%s" if plus_one() else "+1 %s-%s-%s") % (k[:3], k[3:6], k[6:])
    return number
