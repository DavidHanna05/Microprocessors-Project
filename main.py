# Entry point: run `python main.py` to open the simulator window.
# Owner: Member 4 (Phase 0), written by Member 2 with Member 4's permission
# At integration, Member 1 sets window.on_load to a function that parses the text and returns
# Engine(config, program, build) (see gui/main_window.py, load_program).
# To see the window with real stations and CDB before that: python demo_p2.py

from gui.main_window import MainWindow  # The whole GUI


def main():  # Opens the window and waits for the user
    window = MainWindow()  # Empty until a program is loaded
    window.mainloop()  # Tkinter's event loop: runs until the window is closed


if __name__ == "__main__":  # Only when started directly, not when imported by a test
    main()
