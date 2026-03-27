import subprocess

# Run main.py
p1 = subprocess.Popen(["python3", "main.py"])

# Run bot.py
p2 = subprocess.Popen(["python3", "bot.py"])

# Wait for both to finish
p1.wait()
p2.wait()
