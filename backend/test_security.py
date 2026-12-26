from backend.app.security import hash_password, verify_password


password = "MySecretPassword123"

# Hash the password
hashed_password = hash_password(password)

print("Hashed password:", hashed_password)

# Verify the correct password
correct = verify_password(
    password,
    hashed_password
)

print("Correct password:", correct)

# Verify an incorrect password
incorrect = verify_password(
    "WrongPassword123",
    hashed_password
)

print("Incorrect password:", incorrect)