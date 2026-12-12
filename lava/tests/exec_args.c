// A child's command line (GetCommandLine), read with three files of its own open: "go 42" exits
// with 1, a line of x's cut to 255 bytes with 2; anything else with 3 or more. exec_parent.c runs it.
char s[300];
void main()
{int a,b,c,i;
 a=fopen("/LAVA/x1.dat","w");b=fopen("/LAVA/x2.dat","w");c=fopen("/LAVA/x3.dat","w");
 if(!a||!b||!c)exit(4);
 GetCommandLine(s);
 if(putc(65,a)!=65||putc(66,b)!=66||putc(67,c)!=67)exit(5);
 fclose(a);fclose(b);fclose(c);
 if(!strcmp(s,"go 42"))exit(1);
 if(strlen(s)!=255)exit(3);
 for(i=0;i<255;i++)if(s[i]!='x')exit(6);
 exit(2);
}
