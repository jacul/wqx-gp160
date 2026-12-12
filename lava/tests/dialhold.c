// The dial held: from the first key on, CheckKey(128) every 50 ms into log (at $2000), 250 times.
// check_keys.py holds up, down and the press for a second each and counts how long each reads.
char log[250];
int n;
void main()
{WholeScreen(1);
 while (!CheckKey(128)) ;
 for (n = 0; n < 250; n++) {log[n] = CheckKey(128); Delay(50);}
 for (;;) ;
}
