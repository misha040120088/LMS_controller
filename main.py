"""Точка входа: python main.py"""
import customtkinter as ctk

from lms.app import ServerControllerApp


def main():
    root = ctk.CTk()
    ServerControllerApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()