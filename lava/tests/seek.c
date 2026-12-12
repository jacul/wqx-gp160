// Relative seeks must carry between all four bytes of the file position.
#begin 0x4100
char data[600];
char readback[600];
#end

void main()
{char fp;int k,r;
 for(k=0;k<600;k++)data[k]=k;
 fp=fopen("seek.dat","w");*0x2405=(fseek(fp,0,0)==0);fwrite(data,1,600,fp);fclose(fp);
 fp=fopen("seek.dat","r");
 fseek(fp,250,0);r=fseek(fp,20,1);
 *0x2400=(r==270);*0x2401=(getc(fp)==14);
 r=fseek(fp,-257,2);
 *0x2402=(r==343);*0x2403=(getc(fp)==87);
 fseek(fp,0,0);fread(readback,1,600,fp);r=0;
 for(k=0;k<600;k++)if(readback[k]!=(k&255))r++;
 *0x2404=(r==0);
 fclose(fp);
 printf("seek %d %d %d %d %d",*0x2400,*0x2401,*0x2402,*0x2403,*0x2404);
 getchar();
}
