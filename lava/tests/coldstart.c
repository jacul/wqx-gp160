// Files a program makes, as the system keeps them: a folder and two files of 5000 bytes, one in
// it. check_coldstart.py starts the GP160 again from its flash and looks for them.
char buf[1000];
void main()
{int f, i, ok;
 for (i = 0; i < 1000; i++) buf[i] = i * 7;
 ok = MakeDir("/LAVA/keep");
 f = fopen("/LAVA/keep/a.dat", "wb");
 for (i = 0; i < 5; i++) if (fwrite(buf, 1, 1000, f) != 1000) ok = 0;
 fclose(f);
 f = fopen("/LAVA/b.dat", "w");
 for (i = 0; i < 5; i++) if (fwrite(buf, 1, 1000, f) != 1000) ok = 0;
 fclose(f);
 if (ok) *0x2400 = 165;
 for (;;) ;
}
