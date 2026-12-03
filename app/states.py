from aiogram.fsm.state import State, StatesGroup

class AddTransaction(StatesGroup):
    kind = State()
    amount = State()
    currency = State()
    category = State()
    note = State()

class EditTransaction(StatesGroup):
    transaction_id = State()
    amount = State()
