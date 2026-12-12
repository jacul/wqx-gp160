// LAVA 3.0's System functions and SetList, as LeeSoft's LavaX has them. The number of the first
// check that fails is left at 0x2400 (0 for none); 0x2401 and 0x2402 hold FileList's two choices'
// first letters, 0x2403 GetTickCount's ticks over half a second. check_system.py taps FileList.
char names[40];
char attr[30];
char out[16];
// Kind 1: 3 zeros, 2 $FFs, "xy" as it is, 3 'z's; kind 2 added to that: step over 1, take 1,
// add 5, add 1 twice; kind 0: the bytes as they are.
char kind1[] = {9, 0x20, 0x03, 0x42, 0x82, 'x', 'y', 0xC3, 'z'};
char want1[] = {0, 0, 0, 0xFF, 0xFF, 'x', 'y', 'z', 'z', 'z', 0};
char kind2[] = {8, 0x40, 0x01, 0x41, 0x81, 5, 0xC2, 1};
char want2[] = {0, 0xFF, 5, 0, 0, 'x', 'y', 'z', 'z', 'z'};
char kind0[] = {5, 0, 'a', 'b', 'c'};
char want0[] = {'a', 'b', 'c', 0};
int same(char &a[],char &b[],int n)
{while(n--)if(a[n]!=b[n])return 0;
 return 1;
}
void fail(int n)
{*0x2400=n;exit(n);}
void make(char &name[],int n)
{int fp;
 fp=fopen(name,"w");
 while(n--)putc(65,fp);
 fclose(fp);
}
void main()
{long t;
 memset(0x2400,0,4);
 if(System.GetPID()!=0)fail(1);
 System.SetBrightness(5);
 if(System.GetBrightness()!=0)fail(2);
 System.ComOpen();System.ComClose();
 if(System.ComGetc()!=-1)fail(3);
 if(!System.SndIfEnd())fail(4);
 if(System.PY2GB(0,"a",out)!=0)fail(5);
 if(System.PeekMessage(out,1)!=0)fail(6);

 MakeDir("/LavaData");MakeDir("/LavaData/sub");
 make("/LavaData/a.txt",1);make("/LavaData/b.lav",3);make("/LavaData/c.TXT",2);make("/LavaData/noext",4);
 if(System.GetFileNumEx("/LavaData","TXT")!=2)fail(10);
 if(System.GetFileNumEx("/LavaData","lav;txt")!=3)fail(11);
 if(System.GetFileNumEx("/LavaData","*")!=GetFileNum("/LavaData"))fail(12);
 if(System.GetFileNumEx("/LavaData","!d*")!=1)fail(13);
 if(System.GetFileNumEx("/LavaData","!f*")!=GetFileNum("/LavaData")-1)fail(14);
 if(System.GetFileNumEx("/LavaData","")!=2)fail(15);
 if(System.GetFileNumEx("/LavaData","+h!fLAV")!=1)fail(16);
 if(System.GetFileNumEx("/nowhere","*")!=0)fail(17);
 ChDir("/LavaData");
 memset(names,170,40);
 if(System.FindFileEx(0,3,names,8,"txt")!=3)fail(20);
 if(strcmp(names,"..")||strcmp(names+8,"a.txt")||strcmp(names+16,"c.TXT"))fail(21);
 if(names[7]!=170||names[15]!=170||names[23]!=170||names[24]!=170)fail(22);
 memset(names,170,40);
 if(System.FindFileEx(2,5,names,6,"TXT;LAV")!=2)fail(23);
 if(!same(names,"b.lav",5)||names[5]!=170||!same(names+6,"c.TXT",5)||names[11]!=170)fail(24);
 if(System.FindFileEx(1,9,names,16,"!d*")!=1||strcmp(names,"sub"))fail(25);

 if(System.GetFileAttributes("/LavaData/b.lav",attr)!=1)fail(30);
 if(attr[0]!=0||attr[1]!=3||attr[2]||attr[3]||attr[4])fail(31);
 if(attr[5]+(attr[6]<<8)<2000||attr[7]<1||attr[7]>12||attr[8]<1||attr[8]>31)fail(32);
 if(!same(attr+5,attr+13,8)||!same(attr+5,attr+21,8)||attr[9]||attr[12])fail(33);
 if(System.GetFileAttributes("sub",attr)!=1||attr[0]!=16)fail(34);
 if(System.GetFileAttributes("/LavaData/none",attr)!=0)fail(35);

 memset(out,0,16);
 if(System.FlmDecode(kind1,out)!=0)fail(40);
 if(!same(out,want1,11))fail(41);
 System.FlmDecode(kind2,out);
 if(!same(out,want2,10))fail(42);
 System.FlmDecode(kind0,out);
 if(!same(out,want0,4))fail(43);

 t=System.GetTickCount();Delay(500);t=System.GetTickCount()-t;
 *0x2403=t;
 if(t<110||t>150)fail(50);

 SetList(3,128);                        // open on the second file (.. being entry 0)
 if(!FileList(out))fail(60);
 *0x2401=out[0];
 if(!FileList(out))fail(61);            // and again where it was left
 *0x2402=out[0];
 SetList(0,0);
}
