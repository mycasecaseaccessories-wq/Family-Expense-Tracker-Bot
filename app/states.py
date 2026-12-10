from aiogram.fsm.state import State, StatesGroup


class AddTransaction(StatesGroup):
    amount = State()
    currency = State()
    wallet = State()
    category = State()
    note = State()


class EditTransaction(StatesGroup):
    amount = State()
    currency = State()
    category = State()
    note = State()

class ConfirmTransaction(StatesGroup):
    confirm = State()
