from aiogram.fsm.state import State, StatesGroup


class SearchStates(StatesGroup):
    choosing_shop = State()
    setting_filters = State()
    entering_keyword = State()
    entering_category_query = State()
    entering_brand = State()
    entering_price_min = State()
    entering_price_max = State()
    saving_preset_name = State()
    searching = State()


class PresetsStates(StatesGroup):
    viewing = State()


class AdminStates(StatesGroup):
    pass
