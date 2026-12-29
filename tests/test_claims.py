"""Every bug that we say the check looks for. If one of these fails, the claim in the README is false: fix the tool or change the words."""
import json, pathlib, subprocess, sys
import pytest
pytest.importorskip("tree_sitter")
ROOT = pathlib.Path(__file__).parents[1]
H='''import stripe
from django.db import models, transaction
from django.core.cache import cache
from tasks import producer
class Coupon(models.Model):
    left = models.IntegerField()
    class Meta: db_table = "coupon"
class Account(models.Model):
    balance = models.IntegerField()
    class Meta: db_table = "account"
class Entry(models.Model):
    ref = models.CharField(max_length=20)
    class Meta: db_table = "entry"
class Order(models.Model):
    status = models.CharField(max_length=20)
    class Meta: db_table = "orders"
class Price(models.Model):
    amount = models.IntegerField()
    class Meta: db_table = "price"
'''
V={
'lost change':('''def act(request, pk):
    with transaction.atomic():
        c = Coupon.objects.select_for_update().get(pk=pk)
        if c.left > 0:
            c.left = c.left - 1
            c.save()
''','''def act(request, pk):
    c = Coupon.objects.get(pk=pk)
    if c.left > 0:
        c.left = c.left - 1
        c.save()
'''),
'look again':('''def act(request, pk):
    order = Order.objects.get(pk=pk)
    if order.status == "cancelled":
        return
    cancel(order)
def cancel(order):
    with transaction.atomic():
        order = Order.objects.select_for_update().get(pk=order.pk)
        if order.status == "cancelled":
            return
        order.status = "cancelled"
        order.save()
''','''def act(request, pk):
    order = Order.objects.get(pk=pk)
    if order.status == "cancelled":
        return
    cancel(order)
def cancel(order):
    with transaction.atomic():
        order = Order.objects.select_for_update().get(pk=order.pk)
        order.status = "cancelled"
        order.save()
'''),
'halfway':('''def act(request, a, n):
    with transaction.atomic():
        Account.objects.filter(pk=a).update(balance=models.F("balance") - n)
        Entry.objects.create(ref=a)
''','''def act(request, a, n):
    Account.objects.filter(pk=a).update(balance=models.F("balance") - n)
    Entry.objects.create(ref=a)
'''),
'never sent':('''def act(request, pk):
    with transaction.atomic():
        Order.objects.filter(pk=pk, status="new").update(status="paid")
        Entry.objects.create(ref=pk)
''','''def act(request, pk):
    Order.objects.filter(pk=pk, status="new").update(status="paid")
    producer.send_message("order_paid", pk)
'''),
'done too early':('''def act(request, ref, user):
    if Entry.objects.filter(ref=ref).exists():
        return
    with transaction.atomic():
        Entry.objects.create(ref=ref)
        apply_credit(user)
def apply_credit(user):
    Account.objects.filter(pk=user).update(balance=models.F("balance") + 100)
''','''def act(request, ref, user):
    if Entry.objects.filter(ref=ref).exists():
        return
    Entry.objects.create(ref=ref)
    apply_credit(user)
def apply_credit(user):
    Account.objects.filter(pk=user).update(balance=models.F("balance") + 100)
'''),
'twice':('''from celery import shared_task
@shared_task
def act(ref):
    Entry.objects.get_or_create(ref=ref)
''','''from celery import shared_task
@shared_task
def act(ref):
    Entry.objects.create(ref=ref)
'''),
'old copy':('''def show(request, pk):
    v = cache.get("price")
    if v is None:
        v = Price.objects.get(pk=pk)
        cache.set("price", v)
    return v
def act(request, pk, n):
    Price.objects.filter(pk=pk).update(amount=n)
    cache.delete("price")
''','''def show(request, pk):
    v = cache.get("price")
    if v is None:
        v = Price.objects.get(pk=pk)
        cache.set("price", v)
    return v
def act(request, pk, n):
    Price.objects.filter(pk=pk).update(amount=n)
'''),
'cleared early':('''def act(request, pk, n):
    with transaction.atomic():
        Price.objects.filter(pk=pk).update(amount=n)
    cache.delete("price")
''','''def act(request, pk, n):
    with transaction.atomic():
        cache.delete("price")
        Price.objects.filter(pk=pk).update(amount=n)
'''),
'outside call':('''def act(request, pk):
    Order.objects.filter(pk=pk, status="new").update(status="waiting")
''','''def act(request, pk):
    with transaction.atomic():
        Order.objects.filter(pk=pk, status="new").update(status="paid")
        stripe.Charge.create(amount=100)
''')}

KIND = {"lost change": "coupon", "look again": "locks, but never looks again", "halfway": "several writes, no transaction", "never sent": "two stores", "done too early": "marked done before",
        "twice": "a message can arrive twice", "old copy": "a copy nobody refreshes", "cleared early": "copy cleared before", "outside call": "outside call inside a transaction"}


def change(folder, before, after):
    d = folder / "shop"; d.mkdir(); g = lambda *a: subprocess.run(["git", "-C", str(d), "-c", "user.name=t", "-c", "user.email=t@t", *a], check=True, capture_output=True)
    (d / "views.py").write_text(H + before); (d / "urls.py").write_text("from django.urls import path\nfrom views import act\nurlpatterns = [path('act/<int:pk>', act)]\n")
    g("init", "-q"); g("add", "."); g("commit", "-qm", "x"); (d / "views.py").write_text(H + after)
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "before_merge.py"), str(d), "--base", "HEAD", "--json"], capture_output=True, text=True); assert r.returncode in (0, 1), r.stderr
    return json.loads(r.stdout)


@pytest.mark.parametrize("name", V)
def test_the_bug_is_named_when_it_arrives(name, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "c")); safe, bug = V[name]; out = change(tmp_path, safe, bug)
    hit = [a for a in out["added"] if KIND[name] in a["gap"]]; assert hit and hit[0]["seen"] and hit[0]["fact"] and hit[0]["cure"] and out["read"]


@pytest.mark.parametrize("name", V)
def test_the_fix_is_quiet(name, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "c")); safe, bug = V[name]; assert change(tmp_path, bug, safe)["added"] == []
