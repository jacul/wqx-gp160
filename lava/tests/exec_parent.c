long keep=123456789;
char line[300];
void main()
{int r;
 line[0]=1;GetCommandLine(line);*0x2404=(line[0]==0);
 r=Exec("/LAVA/args.lav","go 42",0);*0x2405=r;
 memset(line,'x',299);line[299]=0;
 r=Exec("/LAVA/args.lav",line,0);*0x2406=r;
 r=Exec("/LAVA/child.lav",0,128);
 *0x2400=r;*0x2401=(keep==123456789);
 r=Exec("/LAVA/absent.lav",0,0);*0x2402=(r==-1);
 r=Exec("/LAVA/child.lav",0,0);*0x2403=(r==99);
 printf("exec %d %d %d %d",*0x2400,*0x2401,*0x2402,*0x2403);
 getchar();
}
