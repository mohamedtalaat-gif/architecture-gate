def exactly_15(a):
    if a == 1:
        return 1
    if a == 2:
        return 2
    if a == 3:
        return 3
    if a == 4:
        return 4
    if a == 5:
        return 5
    if a == 6:
        return 6
    if a == 7:
        return 7
    if a == 8:
        return 8
    if a == 9:
        return 9
    if a == 10:
        return 10
    if a == 11:
        return 11
    if a == 12:
        return 12
    if a == 13:
        return 13
    if a == 14:
        return 14
    return 0


def over_by_one(a):
    if a == 1:
        return 1
    if a == 2:
        return 2
    if a == 3:
        return 3
    if a == 4:
        return 4
    if a == 5:
        return 5
    if a == 6:
        return 6
    if a == 7:
        return 7
    if a == 8:
        return 8
    if a == 9:
        return 9
    if a == 10:
        return 10
    if a == 11:
        return 11
    if a == 12:
        return 12
    if a == 13:
        return 13
    if a == 14:
        return 14
    if a == 15:
        return 15
    return 0


def very_complex(a):
    if a == 1:
        return 1
    if a == 2:
        return 2
    if a == 3:
        return 3
    if a == 4:
        return 4
    if a == 5:
        return 5
    if a == 6:
        return 6
    if a == 7:
        return 7
    if a == 8:
        return 8
    if a == 9:
        return 9
    if a == 10:
        return 10
    if a == 11:
        return 11
    if a == 12:
        return 12
    if a == 13:
        return 13
    if a == 14:
        return 14
    if a == 15:
        return 15
    if a == 16:
        return 16
    if a == 17:
        return 17
    if a == 18:
        return 18
    if a == 19:
        return 19
    if a == 20:
        return 20
    if a == 21:
        return 21
    if a == 22:
        return 22
    if a == 23:
        return 23
    if a == 24:
        return 24
    return 0


def mixed(items):
    total = 0
    for i in items:
        if i and i > 0:
            total += i
        elif i:
            total -= 1
    while total > 10:
        total -= 1
    return [x for x in items if x]


def outer(a):
    def inner(b):
        if b == 1:
            return 1
        if b == 2:
            return 2
        if b == 3:
            return 3
        if b == 4:
            return 4
        if b == 5:
            return 5
        if b == 6:
            return 6
        if b == 7:
            return 7
        if b == 8:
            return 8
        if b == 9:
            return 9
        if b == 10:
            return 10
        if b == 11:
            return 11
        if b == 12:
            return 12
        if b == 13:
            return 13
        if b == 14:
            return 14
        if b == 15:
            return 15
        if b == 16:
            return 16
        if b == 17:
            return 17
        if b == 18:
            return 18
        if b == 19:
            return 19
        if b == 20:
            return 20
        return 0
    return inner(a)


class Holder:
    def method(self, a):
        if a == 1:
            return 1
        if a == 2:
            return 2
        if a == 3:
            return 3
        if a == 4:
            return 4
        if a == 5:
            return 5
        if a == 6:
            return 6
        if a == 7:
            return 7
        if a == 8:
            return 8
        if a == 9:
            return 9
        if a == 10:
            return 10
        if a == 11:
            return 11
        if a == 12:
            return 12
        if a == 13:
            return 13
        if a == 14:
            return 14
        if a == 15:
            return 15
        if a == 16:
            return 16
        if a == 17:
            return 17
        if a == 18:
            return 18
        if a == 19:
            return 19
        return 0


def twice(a):
    if a == 1:
        return 1
    if a == 2:
        return 2
    if a == 3:
        return 3
    if a == 4:
        return 4
    if a == 5:
        return 5
    if a == 6:
        return 6
    if a == 7:
        return 7
    if a == 8:
        return 8
    if a == 9:
        return 9
    if a == 10:
        return 10
    if a == 11:
        return 11
    if a == 12:
        return 12
    if a == 13:
        return 13
    if a == 14:
        return 14
    if a == 15:
        return 15
    return 1


def twice(a):
    if a == 1:
        return 1
    if a == 2:
        return 2
    if a == 3:
        return 3
    if a == 4:
        return 4
    if a == 5:
        return 5
    if a == 6:
        return 6
    if a == 7:
        return 7
    if a == 8:
        return 8
    if a == 9:
        return 9
    if a == 10:
        return 10
    if a == 11:
        return 11
    if a == 12:
        return 12
    if a == 13:
        return 13
    if a == 14:
        return 14
    if a == 15:
        return 15
    if a == 16:
        return 16
    return 2
