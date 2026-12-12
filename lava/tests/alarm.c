// A program running while the GP160's alarm goes off: 14000 bytes of globals (past the RAM bank
// boundary at $4000) filled with 90 and checked, 500 at a time, keys polled after each 500, 100
// times (every byte three times and more); then it only polls. At $2000 how many 500s checked
// (2 bytes), at $2002 how many wrong bytes (2 bytes): check_alarm.py reads them once it only
// polls (while it checks, the second RAM bank may be where they are). The system sees to the
// alarm only when a program asks for keys.
int checked, wrong;
char fill[14000];
void main()
{int i, at;
 memset(fill, 90, 14000);
 at = 0;
 while (checked < 100)
  {for (i = at; i < at + 500; i++) if (fill[i] != 90) wrong++;
   at = at + 500;
   if (at >= 14000) at = 0;
   checked++;
   Inkey();
  }
 for (;;) Inkey();
}
