def calculator():
    print('Simple Calculator')
    print('1. Add')
    print('2. Subtract')
    print('3. Multiply')
    print('4. Divide')
    choice = input('Enter choice(1/2/3/4): ')
    if choice in ('1','2','3','4'):
        n1 = float(input('Enter first number: '))
        n2 = float(input('Enter second number: '))
        if choice == '1': print(n1 + n2)
        elif choice == '2': print(n1 - n2)
        elif choice == '3': print(n1 * n2)
        elif choice == '4': print(n1 / n2 if n2 != 0 else 'Error')

if __name__ == '__main__':
    calculator()
