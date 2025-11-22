from decimal import Decimal

from .. import db
from ..models import Fee, FeePayment


def upsert_fee(student_id: int, total_fee: Decimal, paid_amount: Decimal):
    fee = Fee.query.filter_by(student_id=student_id).first()
    balance = total_fee - paid_amount
    if fee:
        fee.total_fee = total_fee
        fee.paid_amount = paid_amount
        fee.balance = balance
    else:
        fee = Fee(
            student_id=student_id,
            total_fee=total_fee,
            paid_amount=paid_amount,
            balance=balance,
        )
        db.session.add(fee)
    db.session.commit()
    return fee


def add_payment(student_id: int, amount: Decimal, remarks: str = ""):
    fee = Fee.query.filter_by(student_id=student_id).first()
    if not fee:
        raise ValueError("Fee record not initialized for this student.")
    fee.paid_amount += amount
    fee.balance = fee.total_fee - fee.paid_amount
    payment = FeePayment(fee_id=fee.id, amount=amount, remarks=remarks)
    db.session.add(payment)
    db.session.commit()
    return payment

