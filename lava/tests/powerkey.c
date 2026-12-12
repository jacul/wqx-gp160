// The power key while a program runs and asks for keys: it counts at $2000 (4 bytes) and polls
// Inkey. check_keys.py presses the power key: the GP160 must switch off, and switched on again
// must have left the program, as it leaves its own apps.
long n;
void main()
{for (;;) {n++; Inkey();}
}
