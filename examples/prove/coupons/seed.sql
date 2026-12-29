create table coupon (code text primary key, left_uses int not null);
create table redemption (id serial primary key, code text not null, at timestamptz default now());
insert into coupon values ('SPRING', 1);
