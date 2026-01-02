from pynput import keyboard

def on_press(key):
    try:
        print(f"Key: {key} | vk: {getattr(key, 'vk', 'N/A')} | code: {getattr(key, 'value', 'N/A')}")
    except Exception as e:
        print(f"Error reading key: {e}")

print("Press your custom mic key (and others). Press Ctrl+C to exit...")

with keyboard.Listener(on_press=on_press) as listener:
    try:
        listener.join()
    except KeyboardInterrupt:
        print("\nDone.")
