// The whole screen, CheckKey(128) polled as games poll it: each change of what it gives goes into
// log (at $2000), how many at n ($2078). check_keys.py taps and presses in turn and reads them.
char log[120];
int n;
void main()
{long k, last;
 WholeScreen(1);
 last = -1;
 for (;;)
  {k = CheckKey(128);
   if (k != last && n < 120) {log[n] = k; n++; last = k;}
   Delay(10);
  }
}
