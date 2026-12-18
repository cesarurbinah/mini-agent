MIN_STOCK = 5

class Inventory:
    def __init__(self):
        self.items = {}

    def add(self, name, quantity):
        self.items[name] = self.items.get(name, 0) + quantity

    def withdraw(self, name, quantity):
        if self.items.get(name, 0) < quantity:
            raise ValueError("Insufficient stock")
        self.items[name] -= quantity
