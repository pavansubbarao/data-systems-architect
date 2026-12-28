-- Two database functions that sell one item. Each is one call, so nothing outside can stop halfway through it.
drop table if exists shop; create table shop(id int primary key, stock int); insert into shop values (1, 10);
drop table if exists sales; create table sales(n int);
create or replace function sell_unsafe() returns int language plpgsql as $$
declare s int;
begin
  select stock into s from shop where id = 1;
  if s < 1 then raise exception 'sold out'; end if;
  insert into sales values (1);
  update shop set stock = s - 1 where id = 1;
  return s - 1;
end $$;
create or replace function sell_safe() returns int language plpgsql as $$
declare s int;
begin
  update shop set stock = stock - 1 where id = 1 and stock > 0 returning stock into s;
  if s is null then raise exception 'sold out'; end if;
  insert into sales values (1);
  return s;
end $$;
