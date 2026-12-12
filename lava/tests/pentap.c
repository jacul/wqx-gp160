// The pen as a busy game polls it: each change of CheckKey(1), polled without a pause, goes into
// log (at $2000) as 1 for up and 2 for down, how many at n ($2078). A tap must read down once.
char log[120];
int n;
void main()
{long k, last;
 WholeScreen(1);
 last = 1;
 for (;;)
  {if (CheckKey(1)) k = 2; else k = 1;
   if (k != last && n < 120) {log[n] = k; n++; last = k;}
  }
}
