// Adding to a reopened file (README.md, Adding to a file), in each mode, to an empty file (0) and
// to one of 3 bytes (1): the mode, what fwrite gave, the file's length after, its last byte.
// Run with vm_try.py; it should show
//   a0:3 3 Z|a1:3 6 Z|r+0:0 0  |r+1:0 3 c|a+0:0 0  |
char buf[32];
int try(char &mode[], int first)
{char fp; int n, w, r;
 DeleteFile("/LavaData/ap.tmp");
 fp = fopen("/LavaData/ap.tmp", "w");
 if (first) fwrite("abc", 1, 3, fp);
 fclose(fp);
 fp = fopen("/LavaData/ap.tmp", mode);
 if (fp == 0) return -9;
 fseek(fp, 0, 2);
 w = fwrite("XYZ", 1, 3, fp);
 fclose(fp);
 fp = fopen("/LavaData/ap.tmp", "r");
 memset(buf, 0, 32);
 r = fread(buf, 1, 32, fp);
 fclose(fp);
 printf("%s%d:%d %d %c|", mode, first, w, r, buf[r-1]);
 return 0;
}
void main()
{
 MakeDir("/LavaData");
 try("a", 0); try("a", 1); try("r+", 0); try("r+", 1); try("a+", 0);
 getchar();
}
