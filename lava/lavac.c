// The LavaX compiler for the GP160, written in LAVA (PLAN.md, The compiler on the GP160). It does
// what lavac.py does, in the same order, so that the two write the same bytes for any source.
// lavac.py compiles it; it runs on the GP160's interpreter, and on lavarun.py to test it.
//
// Jobs in lavac.job (in its folder): a source path, then its output .lav path, a line each.

#define IN_REL      512                 // room before the text read, for macros' values
#define IN_SIZE     1600                // IN_REL, the text read, 0s after it
#define IN_ROOM     1080                // what is read at a time, at most
#define LOOK        160                 // the bytes ahead a token starts with, at least
#define WORD_MOST   128
#define OUT_SIZE    512
#define POOL_SIZE   6000                // macros: their names and values
#define MAC_MOST    400
#define DEPTH_MOST  64
#define C_WORD      1                   // the characters' classes, in cls
#define C_SIGN      2
#define C_BLANK     4
#define C_DIGIT     8
#define C_OPEN      16
#define C_CLOSE     32

char in[IN_SIZE];                       // the text, read from ip to ie
int ip, ie;
long read_base;
int compiling;
int interactive, progress;
void compile_error(int nearby);
void source_folder();
char mapfp;
long source_line, mapped_line;
char mapbuf[8];
char infp;                              // the file read, 0 when it is all in
char lastcr;                            // the last byte read was a CR (a LF after it goes)
char out[OUT_SIZE];                     // what is written, on bytes of it
int on;
char outfp;
char pool[POOL_SIZE];                   // the macros: name, 0, value, 0
int top;
int mac[MAC_MOST];                      // where each is in pool, sorted by name
int mn;
char depth[DEPTH_MOST];                 // the brackets open: the one that closes each
int dn;
char word[WORD_MOST];
char name[WORD_MOST];
char signs[] = "([{)]},;+-*/<>=&|!%^~.:";
char cls[256];                          // each character's classes
char firsts[256];                       // how many macros' names begin with each character
char chunk[64];
char src[WORD_MOST];
char dst[WORD_MOST];
char browse[WORD_MOST];

void fail(char &message[])
{
 printf("\n错误: %s\n", message);
 if (infp) {fclose(infp);infp=0;}
 if (outfp) {fclose(outfp);outfp=0;}
 if (mapfp) {fclose(mapfp);mapfp=0;}
 if(src[0]) compile_error(strcmp(message,"程序内存不够")!=0);
 getchar();
 exit(1);
}

// Leave room for the next guarded frame and fail -> compile_error.
// Longest unguarded descent: 204 bytes. The diagnostic needs another 39 bytes.
// A last local gives this helper's frame end without interpreter-specific functions.
#define ERROR_ROOM 256
void check_memory()
{char last;
 if(&last+1>0x66c0-ERROR_ROOM)
  {WholeScreen(1);SetScreen(1);fail("程序内存不够");}
}

// ------------------------------------------------------------------------------------------
// Reading: the file a buffer at a time, its line ends made single CRs as lavac.py makes them.

int crlf(int at, int n)                 // the LFs in the n bytes at at: after a CR gone, else CRs
{long p; int e;
 e = at + n;
 in[e] = 0;
 if (lastcr && in[at] == 10) {memmove(in + at, in + at + 1, e - at); e--;}
 p = strchr(in + at, 10);
 while (p)
  {if (*(p - 1) == 13 && p > in + at) {memmove(p, p + 1, in + e - p); e--;}
   else p++;
   p = strchr(p, 10);
  }
 lastcr = 0;
 if (e > at) lastcr = in[e - 1] == 13;
 p = strchr(in + at, 10);
 while (p) {*p = 13; p = strchr(p + 1, 10);}
 return e - at;
}

void fill()                             // at least LOOK bytes ahead of ip, or all there are
{int n;
 if (ie - ip >= LOOK) return;
 if (infp == 0) return;
 n = ie - ip;
 read_base = read_base + ip - IN_REL;
 memmove(in + IN_REL - 8, in + ip - 8, n + 8);
 ip = IN_REL;
 ie = IN_REL + n;
 n = fread(in + ie, 1, IN_ROOM - n, infp);
 if (n <= 0) {fclose(infp); infp = 0; n = 0;}
 ie = ie + crlf(ie, n);
 memset(in + ie, 0, 8);
}

void source(char &path[])
{
 infp = fopen(path, "r");
 if (infp == 0) fail("打不开源程序");
 if (getc(infp) == 0) fseek(infp, 24, 0);  // a file of the GP160's own text format
 else rewind(infp);
 read_base = -IN_REL;
 ip = IN_REL;
 ie = IN_REL;
 lastcr = 0;
 in[ip] = 0;
 fill();
}

// ------------------------------------------------------------------------------------------
// Writing: the last byte kept back, so that a space before a sign can go.

void flush()
{
 if (on > 1) {fwrite(out, 1, on - 1, outfp); out[0] = out[on - 1]; on = 1;}
}

void map_line()                         // append compact offset and original source line
{long at;
 if(mapfp==0 || mapped_line==source_line)return;
 at=ftell(outfp)+on;memcpy(mapbuf,&at,4);memcpy(mapbuf+4,&source_line,4);
 if(fwrite(mapbuf,1,8,mapfp)!=8)fail("写不了行号表");
 mapped_line=source_line;
}

void put(int c)
{
 map_line();
 if (on >= OUT_SIZE) flush();
 out[on] = c;
 on++;
}

void puts(char &s[])
{int k;
 for (k = 0; s[k]; k++) put(s[k]);
}

void unspace()
{
 if (on > 0) {if (out[on - 1] == ' ') on--;}
}

// ------------------------------------------------------------------------------------------
// The macros, sorted by name.

int find(char &s[])                     // where the macro of name s is among them, or -1
{int low, high, mid, t;
 low = 0;
 high = mn - 1;
 while (low <= high)
  {mid = (low + high) >> 1;
   t = strcmp(s, pool + mac[mid]);
   if (t == 0) return mid;
   if (t < 0) high = mid - 1;
   else low = mid + 1;
  }
 return -1;
}

int value(int k)                        // macro k's value, where it is in pool
{
 return pool + mac[k] + strlen(pool + mac[k]) + 1;
}

void undefine(int k)
{
 firsts[pool[mac[k]]]--;
 memmove(mac + 2 * k, mac + 2 * k + 2, 2 * (mn - k - 1));
 mn--;
}

void define(char &s[], char &v[])
{int k, low, high, mid;
 k = find(s);
 if (k >= 0) undefine(k);
 if (top + strlen(s) + strlen(v) + 2 > POOL_SIZE) fail("宏太多");
 if (mn >= MAC_MOST) fail("宏太多");
 low = 0;
 high = mn;
 while (low < high)
  {mid = (low + high) >> 1;
   if (strcmp(s, pool + mac[mid]) < 0) high = mid;
   else low = mid + 1;
  }
 memmove(mac + 2 * low + 2, mac + 2 * low, 2 * (mn - low));
 mac[low] = top;
 mn++;
 firsts[s[0]]++;
 strcpy(pool + top, s);
 top = top + strlen(s) + 1;
 strcpy(pool + top, v);
 top = top + strlen(v) + 1;
}

void macros()                           // the macros there are from the start
{
 top = mn = 0;
 memset(firsts, 0, 256);
 define("EOF", "-1");
 define("FALSE", "0");
 define("NULL", "0");
 define("SEEK_CUR", "1");
 define("SEEK_END", "2");
 define("SEEK_SET", "0");
 define("TRUE", "-1");
}

// ------------------------------------------------------------------------------------------
// The preprocessor: the source as the compiler reads it, one compact line (lavac.py's
// preprocess).

void classes()
{int c;
 memset(cls, 0, 256);
 for (c = 0; c < 128; c++) if (isalnum(c)) cls[c] = C_WORD;
 cls['_'] = C_WORD;
 for (c = '0'; c <= '9'; c++) cls[c] = C_WORD | C_DIGIT;
 for (c = 0; signs[c]; c++) cls[signs[c]] = C_SIGN;
 cls['('] = cls['['] = cls['{'] = C_SIGN | C_OPEN;
 cls[')'] = cls[']'] = cls['}'] = C_SIGN | C_CLOSE;
 cls[' '] = cls[9] = cls[13] = C_BLANK;
}

void get_word(char &w[])                // the word at ip into w
{int k;
 k = 0;
 while (cls[in[ip]] & C_WORD)
  {w[k] = in[ip];
   k++;
   ip++;
   if (k >= WORD_MOST - 1) fail("名字太长");
  }
 w[k] = 0;
}

void blanks()                           // spaces and tabs passed
{
 while (in[ip] == ' ' || in[ip] == 9) ip++;
}

int at_end()
{
 return ip >= ie && infp == 0;
}

void count_lines(int start,int end)
{long p;int saved;
 saved=in[end];in[end]=0;p=strchr(in+start,13);
 while(p){source_line++;p=strchr(p+1,13);}
 in[end]=saved;
}

void to_else()                          // on to the next #e (#else or #endif)
{long p;
 for (;;)
  {fill();
   p = strchr(in + ip, '#');
   if (p)
    {count_lines(ip,p-in);ip = p - in;
     fill();
     if (in[ip + 1] == 'e') return;
     ip++;
    }
   else
    {if (at_end()) fail("没有#endif");
     count_lines(ip,ie);ip = ie;
    }
  }
}

void include(char &file[])              // a header pasted in as it is
{char fp; int n, k, e;long resume;
 e = strlen(file);
 if (e >= 2 && file[e - 2] == '.' && tolower(file[e - 1]) == 'y') fail("还不能链接库");
 if (e < 2 || file[e - 2] != '.' || tolower(file[e - 1]) != 'h') return;
 resume=-1;if(infp){resume=ftell(infp);fclose(infp);infp=0;}
 strcpy(name,file);source_folder();fp = fopen(name, "r");
 if (fp == 0) fail("打不开头文件");
 for (;;)
  {n = fread(chunk, 1, 64, fp);
   if (n <= 0) break;
   for (k = 0; k < n; k++) put(chunk[k]);
  }
 fclose(fp);
 source_folder();
 if(resume>=0){infp=fopen(src,"r");if(infp==0)fail("打不开源程序");fseek(infp,resume,0);}
}

void directive()
{int k, c;
 ip++;
 get_word(name);
 blanks();
 if (strcmp(name, "define") == 0)
  {get_word(word);
   blanks();
   k = 0;
   for (;;)                             // to a space, a tab, a line's end or a comment
    {fill();
     if (at_end()) fail("#define没有完");
     name[k] = in[ip];
     k++;
     ip++;
     if (k >= WORD_MOST - 1) fail("宏太长");
     c = in[ip];
     if (c == ' ' || c == 9 || c == 13 || c == '/')
      {if (c == '/' && in[ip + 1] != '/' && in[ip + 1] != '*') continue;
       if (c == ' ' && in[ip + 1] == 39) continue;
       break;
      }
    }
   name[k] = 0;
   define(word, name);
   return;
  }
 if (strcmp(name, "include") == 0)
  {ip++;
   k = 0;
   while (in[ip] != '"' && in[ip] != '>')
    {if (in[ip] == 0 || k >= WORD_MOST - 1) fail("#include没有完");
     word[k] = in[ip];
     k++;
     ip++;
    }
   word[k] = 0;
   ip++;
   include(word);
   return;
  }
 if (strcmp(name, "undef") == 0)
  {get_word(word);
   k = find(word);
   if (k >= 0) undefine(k);
   return;
  }
 if (strcmp(name, "ifdef") == 0 || strcmp(name, "ifndef") == 0)
  {get_word(word);
   k = find(word);                      // yan's: the first macro counts as none in #ifdef
   if (k > 0 && name[2] == 'd') return;
   if (k < 0 && name[2] == 'n') return;
   to_else();
   if (in[ip + 3] == 'd') ip = ip + 6;
   else ip = ip + 5;
   return;
  }
 if (strcmp(name, "else") == 0)
  {to_else();
   ip = ip + 6;
   return;
  }
 if (strcmp(name, "endif") == 0) return;
 if (strcmp(name, "loadall") == 0 || strcmp(name, "code") == 0 || strcmp(name, "begin") == 0
     || strcmp(name, "end") == 0 || strcmp(name, "skip") == 0 || strcmp(name, "loaddata") == 0
     || strcmp(name, "delete") == 0)
  {put('#');
   puts(name);
   c = in[ip];
   if (c) {if (strchr(signs, c)) return;}
   put(' ');
   return;
  }
 fail("不认识的编译命令");
}

void preprocess(char &path[], char &to[])
{int c, k, v, e; long p;
 macros();
 dn = 0;
 on = 0;
 outfp = fopen(to, "w");
 if (outfp == 0) fail("写不了");
 source(path);source_line=1;mapped_line=0;
 mapfp=fopen("/LAVA/lavac.map","w");if(mapfp==0)fail("写不了行号表");
 for (;;)
  {if (ie - ip < LOOK) {fill(); if (at_end()) break;}
   c = in[ip];
   k = cls[c];
   if (k & C_WORD)                      // a word: a macro is replaced and read again
    {e = ip + 1;
     while (cls[in[e]] & C_WORD) e++;
     if (e - ip >= LOOK - 2) fail("名字太长");
     if ((k & C_DIGIT) == 0 && firsts[c])
      {k = in[e];
       in[e] = 0;
       v = find(in + ip);
       in[e] = k;
       if (v >= 0)
        {v = value(v);
         k = strlen(v);
         ip = e - k;
         if (ip < 0) fail("宏太深");
         memcpy(in + ip, v, k);
         continue;
        }
      }
     k = e - ip;
     if (on + k >= OUT_SIZE) flush();
     map_line();memcpy(out + on, in + ip, k);
     on = on + k;
     ip = e;
     c = in[ip];
     if ((cls[c] & C_SIGN) == 0 || (c == '/' && (in[ip + 1] == '/' || in[ip + 1] == '*')))
      {if (on >= OUT_SIZE) flush();
       out[on] = ' ';
       on++;
      }
     continue;                          // (a sign right after it: next)
    }
   if (k & C_BLANK)
    {while (cls[in[ip]] & C_BLANK){if(in[ip]==13)source_line++;ip++;}
     continue;
    }
   if (k & C_SIGN)
    {if (c == '/')
      {if (in[ip + 1] == '/')           // comments
        {for (;;)
          {p = strchr(in + ip, 13);
           if (p) {ip = p - in; break;}
           ip = ie;
           fill();
           if (at_end()) break;
          }
         continue;
        }
       if (in[ip + 1] == '*')
        {ip = ip + 2;
         for (;;)
          {fill();
           p = strstr(in + ip, "*/");
           if (p) {count_lines(ip,p-in+2);ip = p - in + 2; break;}
           if (at_end()) {count_lines(ip,ie);ip = ie; break;}
           if (ip < ie - 1) {count_lines(ip,ie-1);ip = ie - 1;}
          }
         continue;
        }
      }
     if (k & C_OPEN)
      {if (dn >= DEPTH_MOST) fail("括号太多");
       if (c == '(') depth[dn] = ')';
       else depth[dn] = c + 2;
       dn++;
      }
     else if (k & C_CLOSE)
      {if (dn == 0) fail("括号不配对");
       dn--;
       if (depth[dn] != c) fail("括号不配对");
      }
     if (on > 0) {if (out[on - 1] == ' ') on--;}
     if (on >= OUT_SIZE) flush();
     map_line();out[on] = c;
     on++;
     ip++;
     continue;
    }
   if (c == '"')                        // a string, as it is
    {e = ip + 1;
     for (;;)
      {p = strchr(in + e, '"');
       if (p == 0) break;
       e = p - in;
       if (in[e - 1] != 92) break;
       e++;
      }
     if (p && e - ip < OUT_SIZE - 2)    // all of it here
      {e++;
       k = e - ip;
       if (on + k >= OUT_SIZE) flush();
       map_line();memcpy(out + on, in + ip, k);
       on = on + k;
       count_lines(ip,e);ip = e;
       continue;
      }
     put(c);
     ip++;
     for (;;)
      {fill();
       if (at_end()) fail("字符串没有完");
       c = in[ip];
       if (c == 92 && in[ip + 1] == '"') {put(c); put('"'); ip = ip + 2; continue;}
       put(c);
       if(c==13)source_line++;ip++;
       if (c == '"') break;
      }
     continue;
    }
   if (c == 39)                         // a character: its number
    {ip++;
     v = in[ip];
     if (v == 92)
      {ip++;
       v = in[ip];
       if (v == 'n') v = 10;
       else if (v == 'r') v = 13;
       else if (v == 't') v = 9;
       else if (v == '0') v = 0;
      }
     sprintf(word, "%d", v);
     puts(word);
     ip++;
     if (in[ip] != 39) fail("字符常量不止一个字符");
     ip++;
     continue;
    }
   if (c == '#') {directive(); continue;}
   fail("不认识的字符");
  }
 if (dn) fail("括号不配对");
 fwrite(out, 1, on, outfp);
 fclose(outfp);
 outfp = 0;
 fclose(mapfp);mapfp=0;
}

// ------------------------------------------------------------------------------------------

#define JP_FOR 7
#define JP_WHILE 6
#define JP_DO 5
#define JP_IF 4
#define JP_SUB 3
#define JP_LABEL 2
#define JP_BRK 1
#define JP_CONT 0
#define DIM_MAX 5
#define LVM_NULL 255
#define LVM_DO 200
#define LVM_WHILE 199
#define LVM_FOR 198
#define LVM_ELSE 197
#define LVM_IF 196
#define LVM_GOTO 195
#define LVM_RET 194
#define LVM_CONT 193
#define LVM_BRK 192
#define L_B_BRAC 191
#define R_B_BRAC 190
#define LVM_SEMI 189
#define STIR_NUM 188
#define R_S_BRAC 187
#define R_M_BRAC 186
#define L_S_BRAC 185
#define L_M_BRAC 184
#define STRING 183
#define POINT 182
#define LVM_GBUF 181
#define LVM_GRAPH 142
#define LVM_TEXT 141
#define _LVM_T 115
#define LVM_SIGN 140
#define LVM_SIZE 139
#define NUMBER 138
#define LVM_SUB 100
#define LVM_FUN 99
#define LVM_LABEL 98
#define VBACKUP 3
#define VTEMP 2
#define VPART 1
#define VGLOBOLE 0
#define V_POINT 18
#define P_UNI_Q 17
#define G_STU_Q 14
#define G_STU_A 10
#define P_UNI_A 13
#define P_STU_A 11
#define G_STU_V 6
#define UNIT_UNI 8
#define UNIT_STU 6
#define UNIT_QFM 8
#define UNIT_ARR 4
#define UNIT_VAR 0
#define PART_ARR 5
#define GLOB_ARR 4
#define PART_VAR 1
#define GLOB_VAR 0
// The compiling pass. Symbols reuse the preprocessor's pool and index.
// Output is an append-only journal of bounded code blocks and later corrections.
// The last pass applies these records while writing each output block once.
#define CODE_ROOM 1536
#define JUMP_MOST 100
struct Variable {int t,b; long v; int d[5]; char n[128];};
struct Variable cv;
int gn, gtop, local_scope, found;
void compile_error(int nearby)
{int n,c;char fp;long at,line,pos,number;
 at=read_base+ip;line=source_line;
 if(compiling)
  {line=1;fp=fopen("/LAVA/lavac.map","r");
   if(fp)
    {while(fread(mapbuf,1,8,fp)==8)
      {memcpy(&pos,mapbuf,4);memcpy(&number,mapbuf+4,4);if(pos>=at && at>0)break;line=number;}
     fclose(fp);}
  }
 printf("%s:%d @%d ",src,line,at);
 if(nearby)
  {if(compiling)printf("%s: ",cv.n);
   for(n=0;n<40;n++){c=in[ip+n];if(c==0)break;putchar(c);}}
 printf("\n");
 fp=fopen("/LAVA/edit.err","w");
 if(fp)
  {fwrite(src,1,strlen(src),fp);fwrite("\n",1,1,fp);
   sprintf(word,"%d\n",line);fwrite(word,1,strlen(word),fp);fclose(fp);}
}
void restore_source(long start)
{
 if(start>=read_base+IN_REL-8 && start<=read_base+ie){ip=start-read_base;return;}
 if(infp)fclose(infp);
 infp=fopen("/LAVA/lavac.i","r");if(infp==0)fail("打不开中间文件");
 fseek(infp,start,0);ip=IN_REL;ie=IN_REL;read_base=start-IN_REL;lastcr=0;fill();
}
int add[4], scope, hp, fn, ln, sn, ts, sf, la, mai, ma, sub, ary;
int jp_j, jp_i;
char jp_f[80];
long jp_t[8], jp_var, jp_sub;
int jumpkind[JUMP_MOST];
long jumpat[JUMP_MOST];
int jumps;
int ol, oc;
char codebuf[CODE_ROOM];
char journal, late;
long offset, late_size, block_at;
int code_n;
char record[6];
char sig[] = ".\"[(]),;}{";
char operators[] = "!@$~@$++$--$*@$/@$%@$+@$-@$<<$>>$==$!=$<=$>=$>@$<@$&@$|@$^@$&&$||$=@";
char opcodes[] = {41,37,29,30,42,43,44,33,34,45,46,47,48,49,50,51,52,35,36,38,39,40,53};
char oplevels[] = {2,2,2,2,3,3,3,4,4,5,5,6,6,6,6,6,6,7,7,7,8,8,9};

int ch(int k)
{int now;
 fill();
 if(interactive){now=(read_base+ip)>>12;if(now>progress){progress=now;printf("%dK ",now*4);}}
 return in[ip+k];
}
void advance(int n) {ip=ip+n;}
void str_get() {fill(); get_word(cv.n);}
void emit_flush()
{
 if (code_n == 0) return;
 memcpy(record, &block_at, 4);
 memcpy(record+4, &code_n, 2);
 if (fwrite(record,1,6,journal)!=6) fail("写不了代码");
 if (fwrite(codebuf,1,code_n,journal)!=code_n) fail("写不了代码");
 code_n=0;
}
void emit(long data, int n)
{int k; long pos;
 if (late) pos=late_size+4194304; else pos=offset;
 if (code_n && block_at+code_n!=pos) emit_flush();
 if (code_n+n>CODE_ROOM) emit_flush();
 if (code_n==0) block_at=pos;
 for(k=0;k<n;k++) {codebuf[code_n]=data; code_n++; data=data>>8;}
 if(late) late_size=late_size+n; else offset=offset+n;
}
void patch(long at, long data, int n)
{int k;
 for(k=0;k<n;k++)if(at+k>=block_at && at+k<block_at+code_n)
  codebuf[at+k-block_at]=(data>>(8*k));
 if(at>=block_at && at+n<=block_at+code_n)
  {for(k=0;k<n;k++){codebuf[at-block_at+k]=data;data=data>>8;} return;}
 memcpy(record,&at,4); memcpy(record+4,&n,2);
 if(fwrite(record,1,6,journal)!=6) fail("写不了修正表");
 if(fwrite(&data,1,n,journal)!=n) fail("写不了修正表");
}
void move_code(int n)
{
 if(n<0)
  {if(-n>code_n) fail("代码缓冲区回退太远"); code_n=code_n+n; offset=offset+n;}
 else while(n) {emit(0,1);n--;}
}
void tmp_emit(long data,int n) {late=1;emit(data,n);late=0;}
long written(int temp) {if(temp)return late_size;return offset;}
void init_emit(long data,int n,int temp) {if(temp)tmp_emit(data,n);else emit(data,n);}

// Symbol records: type, byte size, value, dimensions (18 bytes), name and NUL.
int symfind(char &s[],int low,int high)
{int mid,t;
 while(low<high)
  {mid=(low+high)>>1;t=strcmp(s,pool+mac[mid]+18);
   if(t==0)return mid;
   if(t<0)high=mid;else low=mid+1;
  }
 return -1;
}
int lookup()
{int k;
 k=-1;
 if(local_scope)k=symfind(cv.n,gn,mn);
 if(k<0)k=symfind(cv.n,0,gn);
 found=k;return k;
}
int sav_var()
{int k,low,high,mid,n;
 if(lookup()>=0)return 1;
 n=strlen(cv.n)+19;
 if(top+n>POOL_SIZE || mn>=MAC_MOST)fail("名字表满了");
 if(local_scope){low=gn;high=mn;}else{low=0;high=gn;}
 while(low<high)
  {mid=(low+high)>>1;
   if(strcmp(cv.n,pool+mac[mid]+18)<0)high=mid;else low=mid+1;
  }
 if(cv.t==4 || cv.t==5 || (cv.t>=10 && cv.t<=13) || cv.t==22 || cv.t==23
    || (cv.t>=28 && cv.t<=31))cv.d[cv.d[0]]=cv.d[4];
 memmove(mac+2*low+2,mac+2*low,2*(mn-low));
 mac[low]=top;memcpy(pool+top,cv,n);top=top+n;mn++;
 if(local_scope==0)gn++;
 found=low;return 0;
}
// Built-in function entries are generated from lavac.py's GP160 table at development time.
char builtins[] = {128,1,0,112,117,116,99,104,97,114,0,129,0,1,103,101,116,99,104,97,114,0,130,0,0,112,114,105,110,116,102,0,131,2,0,115,116,114,99,112,121,0,132,1,1,115,116,114,108,101,110,0,133,1,0,83,101,116,83,99,114,101,101,110,0,134,1,0,85,112,100,97,116,101,76,67,68,0,135,1,0,68,101,108,97,121,0,136,6,0,87,114,105,116,101,66,108,111,99,107,0,137,0,0,82,101,102,114,101,115,104,0,138,4,0,84,101,120,116,79,117,116,0,139,5,0,66,108,111,99,107,0,140,5,0,82,101,99,116,97,110,103,108,101,0,141,1,0,101,120,105,116,0,142,0,0,67,108,101,97,114,83,99,114,101,101,110,0,143,1,1,97,98,115,0,144,0,1,114,97,110,100,0,145,1,0,115,114,97,110,100,0,146,2,0,76,111,99,97,116,101,0,147,0,1,73,110,107,101,121,0,148,3,0,80,111,105,110,116,0,149,2,1,71,101,116,80,111,105,110,116,0,150,5,0,76,105,110,101,0,151,6,0,66,111,120,0,152,5,0,67,105,114,99,108,101,0,153,6,0,69,108,108,105,112,115,101,0,154,0,0,66,101,101,112,0,155,1,1,105,115,97,108,110,117,109,0,156,1,1,105,115,97,108,112,104,97,0,157,1,1,105,115,99,110,116,114,108,0,158,1,1,105,115,100,105,103,105,116,0,159,1,1,105,115,103,114,97,112,104,0,160,1,1,105,115,108,111,119,101,114,0,161,1,1,105,115,112,114,105,110,116,0,162,1,1,105,115,112,117,110,99,116,0,163,1,1,105,115,115,112,97,99,101,0,164,1,1,105,115,117,112,112,101,114,0,165,1,1,105,115,120,100,105,103,105,116,0,166,2,0,115,116,114,99,97,116,0,167,2,1,115,116,114,99,104,114,0,168,2,1,115,116,114,99,109,112,0,169,2,1,115,116,114,115,116,114,0,170,1,1,116,111,108,111,119,101,114,0,171,1,1,116,111,117,112,112,101,114,0,172,3,0,109,101,109,115,101,116,0,173,3,0,109,101,109,99,112,121,0,174,2,1,102,111,112,101,110,0,175,1,0,102,99,108,111,115,101,0,176,4,1,102,114,101,97,100,0,177,4,1,102,119,114,105,116,101,0,178,3,1,102,115,101,101,107,0,179,1,1,102,116,101,108,108,0,180,1,1,102,101,111,102,0,181,1,0,114,101,119,105,110,100,0,182,1,1,103,101,116,99,0,183,2,1,112,117,116,99,0,184,0,0,115,112,114,105,110,116,102,0,185,1,1,77,97,107,101,68,105,114,0,186,1,1,68,101,108,101,116,101,70,105,108,101,0,187,0,1,71,101,116,109,115,0,188,1,1,67,104,101,99,107,75,101,121,0,189,3,0,109,101,109,109,111,118,101,0,190,2,1,67,114,99,49,54,0,191,3,0,83,101,99,114,101,116,0,192,1,1,67,104,68,105,114,0,193,1,1,70,105,108,101,76,105,115,116,0,194,1,0,71,101,116,84,105,109,101,0,195,1,0,83,101,116,84,105,109,101,0,196,1,1,71,101,116,87,111,114,100,0,197,1,0,88,68,114,97,119,0,198,1,0,82,101,108,101,97,115,101,75,101,121,0,199,6,0,71,101,116,66,108,111,99,107,0,200,1,1,83,105,110,0,201,1,1,67,111,115,0,202,3,0,70,105,108,108,65,114,101,97,0,203,1,1,83,101,116,71,114,97,112,104,77,111,100,101,0,204,1,0,83,101,116,66,103,67,111,108,111,114,0,205,1,0,83,101,116,70,103,67,111,108,111,114,0,206,2,0,83,101,116,76,105,115,116,0,207,1,0,70,97,100,101,0,208,3,1,69,120,101,99,0,209,3,1,70,105,110,100,70,105,108,101,0,210,1,1,71,101,116,70,105,108,101,78,117,109,0,213,3,1,83,101,116,80,97,108,101,116,116,101,0,214,1,0,71,101,116,67,111,109,109,97,110,100,76,105,110,101,0,224,1,0,87,104,111,108,101,83,99,114,101,101,110,0,225,0,1,80,101,110,88,0,226,0,1,80,101,110,89,0,227,1,0,73,110,112,117,116,83,101,115,115,105,111,110,0,228,2,1,65,115,99,105,105,82,117,110,0,0};

int keyword()
{
 if(strcmp(cv.n,"if")==0)return 196;
 if(strcmp(cv.n,"while")==0)return 199;
 if(strcmp(cv.n,"do")==0)return 200;
 if(strcmp(cv.n,"for")==0)return 198;
 if(strcmp(cv.n,"break")==0)return 192;
 if(strcmp(cv.n,"continue")==0)return 193;
 if(strcmp(cv.n,"return")==0)return 194;
 if(strcmp(cv.n,"goto")==0)return 195;
 if(strcmp(cv.n,"sizeof")==0)return 139;
 if(strcmp(cv.n,"_TEXT")==0)return 141;
 if(strcmp(cv.n,"_GRAPH")==0)return 142;
 if(strcmp(cv.n,"_GBUF")==0)return 181;
 if(strcmp(cv.n,"else")==0)return 197;
 return -1;
}
int seek_var()
{int k;
 if(lookup()>=0){memcpy(cv,pool+mac[found],18+strlen(pool+mac[found]+18)+1);return 0;}
 k=0;
 while(builtins[k])
  {if(firsts[builtins[k]]==0 && strcmp(cv.n,builtins+k+3)==0)
    {cv.t=LVM_FUN;cv.b=builtins[k+2];cv.v=builtins[k];
     memset(cv.d,0,10);cv.d[1]=builtins[k+1];return 0;}
   k=k+4+strlen(builtins+k+3);
  }
 return 1;
}
int system_name()                 // System.Name, the name in cv: the call System makes of it
{int i,k;                                // (names in the code, not the globals' RAM; each short,
 i= -1;                                  // as the ring of strings has 512 bytes)
 if(!strcmp(cv.n,"GetPID"))i=0;
 if(!strcmp(cv.n,"SetBrightness"))i=1;
 if(!strcmp(cv.n,"GetBrightness"))i=2;
 if(!strcmp(cv.n,"ComOpen"))i=3;
 if(!strcmp(cv.n,"ComClose"))i=4;
 if(!strcmp(cv.n,"ComWaitReady"))i=5;
 if(!strcmp(cv.n,"ComSetTimer"))i=6;
 if(!strcmp(cv.n,"ComGetc"))i=7;
 if(!strcmp(cv.n,"ComPutc"))i=8;
 if(!strcmp(cv.n,"ComRead"))i=9;
 if(!strcmp(cv.n,"ComWrite"))i=10;
 if(!strcmp(cv.n,"ComXor"))i=11;
 if(!strcmp(cv.n,"RamRead"))i=12;
 if(!strcmp(cv.n,"DiskReclaim"))i=13;
 if(!strcmp(cv.n,"DiskCheck"))i=14;
 if(!strcmp(cv.n,"FlmDecode"))i=15;
 if(!strcmp(cv.n,"SndPlay"))i=16;
 if(!strcmp(cv.n,"SndOpen"))i=17;
 if(!strcmp(cv.n,"SndClose"))i=18;
 if(!strcmp(cv.n,"SndIfEnd"))i=19;
 if(!strcmp(cv.n,"PY2GB"))i=20;
 if(!strcmp(cv.n,"SndPlayFile"))i=21;
 if(!strcmp(cv.n,"SndSetVolume"))i=22;
 if(!strcmp(cv.n,"SndGetVolume"))i=23;
 if(!strcmp(cv.n,"SndStop"))i=24;
 if(!strcmp(cv.n,"SndPause"))i=25;
 if(!strcmp(cv.n,"SndResume"))i=26;
 if(!strcmp(cv.n,"SndGetPlay"))i=27;
 if(!strcmp(cv.n,"Idle"))i=28;
 if(!strcmp(cv.n,"FindFileEx"))i=29;
 if(!strcmp(cv.n,"GetFileNumEx"))i=30;
 if(!strcmp(cv.n,"GetTickCount"))i=31;
 if(!strcmp(cv.n,"PeekMessage"))i=32;
 if(!strcmp(cv.n,"GetFileAttributes"))i=33;
 if(i<0)return 1;
 k=*("BCBAABDBDFFFHBBFFBBBHHDBBBBBBLFBFF"+i)-65;                         // parameters * 2 + gives a value
 cv.t=LVM_FUN;cv.b=k&1;cv.v=211+(i<<8);
 memset(cv.d,0,10);cv.d[1]=k>>1;
 return 0;
}
void found_save() {memcpy(pool+mac[found],cv,18);}
void sav_jmp(int kind,long at)
{
 if(jumps>=JUMP_MOST)fail("跳转表满了");
 jumpkind[jumps]=kind;jumpat[jumps]=at;jumps++;
}
int seek_jmp(int kind,int data)
{int k;
 for(k=0;k<jumps;k++)if(jumpkind[k]==kind)
  {patch(jumpat[k],offset+data,3);jumps--;
   memmove(jumpkind+2*k,jumpkind+2*k+2,2*(jumps-k));
   memmove(jumpat+4*k,jumpat+4*k+4,4*(jumps-k));return 1;}
 return 0;
}
int chk_byte(char &s[])
{
 if(strcmp(s,"char")==0)return 1;
 if(strcmp(s,"int")==0)return 2;
 if(strcmp(s,"long")==0)return 4;
 if(strcmp(s,"void")==0)return 0;
 if(strcmp(s,"struct")==0)return UNIT_STU;
 if(strcmp(s,"union")==0)return UNIT_UNI;
 if(strcmp(s,"static")==0)return -1;
 return -2;
}
long num_get()
{int sign,rad,c;long num;
 sign=1;
 if(ch(0)==43)advance(1);else if(ch(0)==45){sign=-1;advance(1);}
 rad=10;
 if(ch(0)==48)
  {advance(1);if((ch(0)|32)==120){rad=16;advance(1);}else rad=8;}
 num=0;
 while(isxdigit(ch(0)))
  {c=ch(0);advance(1);
   if(isdigit(c))num=num*rad+(c&15);
   else if(rad==16)num=num*rad+(c|32)-87;
   else fail("数字中有字母");
  }
 if(isalnum(ch(0)))fail("数字后有字母");
 return num*sign;
}
long calc()
{long n[20],a,b;char ops[20];int nn,no,op,c;
 check_memory();
 nn=0;no=0;
 if(ch(0)!=40){n[nn]=num_get();nn++;}
 for(;;)
  {c=ch(0);
   if(isdigit(c)){n[nn]=num_get();nn++;}
   else if(c==40){advance(1);n[nn]=calc();nn++;advance(1);}
   else
    {while(no && nn>=2)
      {op=ops[no-1];
       if((op==43 || op==45) && (c==42 || c==47 || c==37))break;
       no--;nn--;b=n[nn];nn--;a=n[nn];
       if(op==43)a=a+b;else if(op==45)a=a-b;else if(op==42)a=a*b;
       else {if(b==0)fail("除以零");if(op==47)a=a/b;else a=a%b;}
       n[nn]=a;nn++;
      }
     if(c==43 || c==45 || c==42 || c==47 || c==37)
      {if(no>=20)fail("常量太复杂");ops[no]=c;no++;advance(1);}
     else return n[0];
    }
   if(nn>=20)fail("常量太复杂");
  }
}
int escaped()
{int c;
 c=ch(0);
 if(c==92)
  {advance(1);c=ch(0);
   if(c==110)c=10;else if(c==114)c=13;else if(c==116)c=9;else if(c==98)c=8;}
 return c;
}
int var_init(int temp)
{long start;int c,m;
 check_memory();
 start=written(temp);
 if(ch(0)==34)
  {for(;;){advance(1);if(ch(0)==34)break;init_emit(escaped(),1,temp);}
   init_emit(0,1,temp);
   if(cv.d[0]>1)
    {m=cv.d[cv.d[0]-1]+start-written(temp);
     while(m>0){init_emit(0,1,temp);m--;}
    }
  }
 else
  {advance(1);
   for(;;)
    {c=ch(0);
     if(isdigit(c) || c==45)init_emit(num_get(),cv.b,temp);
     else if(c==44)advance(1);
     else if(c==123 || c==34)var_init(temp);
     else if(c==125)break;
     else fail("初始值不是数字");
    }
  }
 advance(1);return written(temp)-start;
}
void var_write(int flag,int mode,int snum)
{int size,n,default,kind,k,c;long at,start;
 size=cv.b;
 if(ch(0)==38)mode=mode+V_POINT;
 for(;;)
  {advance(1);str_get();cv.b=size;
   if(ch(0)!=40)
    {n=1;default=0;
     if(ch(0)==91)
      {kind=UNIT_ARR;memset(cv.d,0,10);advance(1);
       if(ch(0)==93)default=1;else n=calc();
       cv.d[0]=1;
       for(;;)
        {advance(1);if(ch(0)!=91)break;
         if(cv.d[0]>DIM_MAX-2)fail("数组维数太多");
         advance(1);cv.d[cv.d[0]]=calc();n=n*cv.d[cv.d[0]];cv.d[0]++;
        }
      }
     else kind=UNIT_VAR;
     if(ch(0)==61)
      {advance(1);
       if((mode&1) && sf==0)
        {if(kind!=UNIT_VAR)fail("局部数组不能初始化");
         if(mode>=V_POINT)k=2;else k=size;
         emit(3,1);emit(add[scope]|((k|128)<<16),4);
         if(k>2)emit(3,1);else emit(k,1);
         emit(calc(),k);emit(14389,2);
        }
       else
        {if(jp_var)
          {tmp_emit(65,1);tmp_emit(add[scope],2);at=late_size;tmp_emit(size*n,2);}
         else {emit(65,1);emit(add[scope],2);at=offset;emit(size*n,2);}
         if(kind==UNIT_VAR)init_emit(calc(),size,jp_var!=0);
         else
          {k=var_init(jp_var!=0);
           if(jp_var)patch(at+4194304,k,2);else patch(at,k,2);
           if(default)n=k/size;else if(k>n*size)fail("初始值太多");
          }
         if(jp_var==0)ary=ary+offset-at+3;
        }
      }
     else if(default && mode<V_POINT)fail("数组没有大小");
     n=size*n;cv.d[4]=n;if(mode>=V_POINT)n=2;
     cv.t=mode+kind;cv.v=(snum<<16)|add[scope];
     if(scope==VTEMP)
      {k=strlen(cv.n);cv.n[k]=sn;cv.n[k+1]=0;
       if(flag==UNIT_STU)add[scope]=add[scope]+n;
       else {cv.v=cv.v&0xFFFF0000;if(n>add[scope])add[scope]=n;}
      }
     else add[scope]=add[scope]+n;
    }
   else
    {start=read_base+ip;advance(1);cv.t=LVM_SUB;cv.v=0;fn++;
     memset(cv.d,0,10);cv.d[0]=fn;
     for(;;)
      {c=ch(0);advance(1);if(c==41)break;
       if(ch(0)==44 || ch(0)==41)cv.d[1]++;
      }
     if(ch(0)!=59){restore_source(start);return;}
    }
   if(sav_var())fail("名字重复声明");
   if(ch(0)!=44)break;
  }
 while(ch(0)==59)advance(1);
}
void par_write(int mode,int snum)
{int c,kind;
 c=ch(0);advance(1);if(c==38)mode=mode+V_POINT;str_get();
 if(ch(0)==91)
  {kind=UNIT_ARR;memset(cv.d,0,10);advance(1);if(ch(0)!=93)calc();cv.d[0]=1;
   for(;;){advance(1);if(ch(0)!=91)break;advance(1);cv.d[cv.d[0]]=calc();cv.d[0]++;}
  }
 else kind=UNIT_VAR;
 cv.t=mode+kind;cv.v=(snum<<16)|add[scope];add[scope]=add[scope]+4;
 if(sav_var())fail("参数重复声明");
}
void function_head()
{int params,b,num;long pos;
 if(jp_var==0)
  {if(la)emit(68,1);jp_var=offset+1;emit(60,3);emit(59,4);}
 sub=cv.b;ma=0;
 if(strcmp(cv.n,"main")==0){ma=1;mai=1;patch(jp_var+3,offset,3);}
 cv.v=offset;params=cv.d[1];b=cv.b;pos=cv.v;
 if(sav_var())
  {fn--;memcpy(cv,pool+mac[found],18);
   if(cv.v)fail("函数重复定义");
   if(cv.b!=b || cv.d[1]!=params)fail("函数与声明不同");
   cv.v=pos;found_save();
   while(seek_jmp(cv.d[0]+(JP_SUB<<13),0)){}
  }
 local_scope=1;gtop=top;ts=sn;scope=VPART;advance(1);
 while(ch(0)!=41)
  {str_get();cv.b=chk_byte(cv.n);if(cv.b<0)fail("参数类型不认识");
   if(cv.b<=4)par_write(VPART,0);
   else {advance(1);str_get();if(seek_var())fail("结构不存在");par_write((cv.t&254)+VPART-UNIT_QFM,cv.v);}
   if(ch(0)!=41)advance(1);
  }
 jp_sub=offset+1;emit(62,3);emit(params,1);advance(2);
}
int struct_head(int kind)
{struct Variable e;int named,flag,first_self,k,size;
 check_memory();
 memset(e,0,146);
 if(ch(0)==32)
  {advance(1);str_get();
   if(ch(0)==32 || ch(0)==38)
    {if(seek_var())fail("结构不存在");var_write(0,(cv.t&254)+kind-UNIT_QFM,cv.v);return kind;}
   strcpy(e.n,cv.n);e.t=kind+cv.b+UNIT_QFM;named=1;
  }
 else {e.t=kind+cv.b;named=0;}
 kind=scope;scope=VTEMP;add[VTEMP]=0;first_self=-1;flag=cv.b;sn++;advance(1);
 while(ch(0)!=125)
  {str_get();cv.b=chk_byte(cv.n);if(cv.b<0)fail("成员类型不认识");
   if(cv.b<=4)var_write(flag,kind,0);
   else
    {advance(1);str_get();
     if(seek_var())
      {if(strcmp(e.n,cv.n))fail("结构不存在");if(first_self<0)first_self=top;cv.v=sn;cv.t=e.t;}
     var_write(flag,(cv.t&254)+kind-UNIT_QFM,cv.v);
    }
  }
 size=add[VTEMP];scope=kind;
 if(first_self>=0)
  {for(k=0;k<mn;k++)if(mac[k]>=first_self)
    {memcpy(cv,pool+mac[k],18);
     if((cv.t>=G_STU_V && cv.t<=P_UNI_A) || (cv.t>=V_POINT+G_STU_V && cv.t<32))
      {cv.b=size;memcpy(pool+mac[k],cv,18);}
    }
  }
 cv.b=size;
 if(named)
  {e.b=size;e.v=sn;memcpy(cv,e,146);if(sav_var())fail("结构重复定义");
   if(ch(1)!=59){e.t=e.t-UNIT_QFM;memcpy(cv,e,146);var_write(0,e.t,sn);return kind;}
   advance(2);return kind;
  }
 cv.t=e.t;var_write(0,e.t,sn);return kind;
}
void head_write()
{int kind;
 kind=scope;
 for(;;)
  {cv.b=chk_byte(cv.n);if(cv.b< -1)break;
   if(cv.b<0){sf=kind|(scope<<4);kind=VGLOBOLE;scope=VGLOBOLE;advance(1);str_get();continue;}
   if(cv.b<=4){var_write(0,kind,0);if(ch(0)==40){function_head();kind=scope;}}
   else kind=struct_head(kind);
   if(sf){scope=sf>>4;kind=sf&15;sf=0;}
   str_get();
  }
 advance(-strlen(cv.n));
}
void source_folder()
{int k,last;
 last=-1;for(k=0;src[k];k++)if(src[k]==47)last=k;
 if(last>=0){memcpy(word,src,last+1);word[last+1]=0;ChDir(word);}
 else ChDir("/LAVA");
}
void load_data()
{int c,k,fp,n;long start,size,at;
 if(ch(0)!=61)fail("#loaddata没有=");advance(1);
 if(isalpha(ch(0)))
  {str_get();if(strcmp(cv.n,"load"))fail("#loaddata不是load");
   if(ch(0)!=40 || ch(1)!=34)fail("load没有文件名");advance(2);k=0;
   while(ch(0)!=34){if(k>=127 || ch(0)==0)fail("文件名太长");name[k]=ch(0);k++;advance(1);}
   name[k]=0;advance(1);start=0;size=0;
   if(ch(0)==44){advance(1);start=calc();if(ch(0)==44){advance(1);size=calc();}}
   if(ch(0)!=41)fail("load没有)");advance(1);
   // The input, journal and data file fit the three available file handles.
   source_folder();fp=fopen(name,"r");if(fp==0)fail("打不开数据文件");
   fseek(fp,0,2);n=ftell(fp);if(start>0)n=n-start;else start=0;
   if(n<0)n=0;if(size>0 && size<n)n=size;
   fseek(fp,start,0);emit(n,2);
   while(n>0){c=getc(fp);if(c<0)break;emit(c,1);n--;}
   fclose(fp);return;
  }
 at=offset;emit(cv.b,2);
 if(cv.t==GLOB_VAR || isdigit(ch(0)))emit(calc(),cv.b);
 else patch(at,var_init(0),2);
 if(scope==VGLOBOLE)ary=ary+offset-at+3;
}
int compile_directive()
{int c,k,n;
 str_get();strcpy(word,cv.n);
 if(strcmp(word,"loadall")==0){la=1;if(ch(0)==32)advance(1);return LVM_NULL;}
 if(strcmp(word,"code")==0)
  {if(ch(0)!=123)fail("#code没有{");
   for(;;)
    {c=ch(0);advance(1);if(c==125)break;
     if(ch(0)==34)
      {for(;;){advance(1);if(ch(0)==34)break;emit(escaped(),1);}advance(1);}
     else emit(calc(),1);
    }
   if(ch(0)!=59)fail("#code没有;");advance(1);return LVM_NULL;
  }
 if(strcmp(word,"loaddata")==0)
  {if(ch(0)!=32)fail("#loaddata没有目标");advance(1);emit(65,1);
   if(ch(0)==95 || isalpha(ch(0)))
    {str_get();if(seek_var())fail("名字未声明");if(cv.t&1)fail("#loaddata目标是局部变量");}
   else {cv.v=calc();cv.b=1;cv.t=255;}
   emit(cv.v,2);load_data();if(ch(0)!=59)fail("#loaddata没有;");advance(1);return LVM_NULL;
  }
 if(strcmp(word,"begin")==0 || strcmp(word,"skip")==0 || strcmp(word,"delete")==0)
  {if(ch(0)!=32)fail("编译命令没有参数");advance(1);}
 if(strcmp(word,"begin")==0){add[VBACKUP]=add[scope];add[scope]=calc();}
 else if(strcmp(word,"end")==0)add[scope]=add[VBACKUP];
 else if(strcmp(word,"skip")==0)add[scope]=add[scope]+calc();
 else if(strcmp(word,"delete")==0)
  {if(ch(0)!=95 && isalpha(ch(0))==0)fail("#delete没有名字");str_get();
   if(lookup()>=0)
    {k=found;if(k<gn)gn--;mn--;memmove(mac+2*k,mac+2*k+2,2*(mn-k));}
   else
    {if(seek_var())fail("名字未声明");firsts[cv.v]=1;}
  }
 else fail("不认识的编译命令");
 if(ch(0)==32)advance(1);return LVM_NULL;
}
int sign_get()
{int c,k,n,at,before;long q;
 c=ch(0);q=0;if(c)q=strchr(sig,c);
 if(q){if(c==40)ol=1;else ol=10;oc=0;advance(1);return POINT+q-sig;}
 at=-1;
 for(k=0;k<23;k++)if(operators[3*k]==c && operators[3*k+1]==ch(1)){at=k;break;}
 advance(1);
 if(at>=0)advance(1);
 else
  {for(k=0;k<23;k++)if(operators[3*k]==c && operators[3*k+1]==64){at=k;break;}
   if(at<0){if(c==35)return compile_directive();fail("不认识的运算符");}
  }
 ol=oplevels[at];oc=opcodes[at];
 if(at==2 || at==3)
  {before=in[ip-3];if((isalnum(before) || before==95 || before==93 || before==41) && isalnum(ch(0))==0)oc=oc+2;}
 return LVM_SIGN;
}
int mark()
{int c,k;
 for(;;)
  {ol=0;oc=0;c=ch(0);
   if(c==95 || isalpha(c))
    {str_get();
     if(ch(0)==46 && strcmp(cv.n,"System")==0)   // System.Name
      {advance(1);fill();get_word(cv.n);if(system_name())fail("名字未声明");return cv.t;}
     if(chk_byte(cv.n)!= -2){head_write();continue;}
     if(ch(0)==58)
      {advance(1);cv.t=LVM_LABEL;cv.v=offset;memset(cv.d,0,10);cv.d[0]=ln;ln++;
       if(sav_var())
        {ln--;memcpy(cv,pool+mac[found],18);if(cv.v)fail("标号重复");
         cv.v=(cv.v&255)|((offset&0xFFFFFF)<<8);found_save();
         while(seek_jmp(cv.d[0]+(JP_LABEL<<13),0)){}
        }
       continue;
      }
     if(seek_var()==0)return cv.t;
     k=keyword();if(k>=0)return k;fail("名字未声明");
    }
   if(isdigit(c)){cv.v=num_get();return NUMBER;}
   return sign_get();
  }
}
// Expressions keep symbol metadata only; the 128-byte name is not live across recursion.
struct ExprVariable {int t,b; long v; int d[5];};
void expression(int cmd);
int idx_count;
int index_into(struct ExprVariable &e)
{int i,cmd;
 i=0;
 for(;;)
  {expression(mark());if(i){emit(33,1);hp--;}
   i++;
   if(i<e.d[0]){emit(71,1);emit(e.d[i],2);}
   else if(i>e.d[0])fail("数组下标太多");
   cmd=mark();if(cmd!=L_M_BRAC){idx_count=i;return cmd;}
  }
}
int amp_before() {return in[ip-strlen(cv.n)-4]==38;}
long choose(int condition,long yes,long no) {if(condition)return yes;return no;}
int unescape(int c)
{if(c==110)return 10;if(c==114)return 13;if(c==116)return 9;if(c==98)return 8;return c;}
// State labels use small entry stubs. Each forward body label has one reference.
// Repeated transitions go to labels already defined, matching LavaX label encoding.
void expression(int cmd)
{struct ExprVariable e;
 long ev,ev2,v;int i,j,k,f,tv,sv,c,before,onum,tlevel,tcode;char ostack[40][2];
 goto EX_INIT;
EX_START: goto BODY_START;
EX_VAR_DEAL: goto BODY_VAR_DEAL;
EX_VAR_GIVE: goto BODY_VAR_GIVE;
EX_VAR_GET: goto BODY_VAR_GET;
EX_ADD_GET: goto BODY_ADD_GET;
EX_ARR_GIVE: goto BODY_ARR_GIVE;
EX_ARR_GET: goto BODY_ARR_GET;
EX_STU_LOOP: goto BODY_STU_LOOP;
EX_SPT_START: goto BODY_SPT_START;
EX_STU_GIVE: goto BODY_STU_GIVE;
EX_STU_GET: goto BODY_STU_GET;
EX_VPT_DEAL: goto BODY_VPT_DEAL;
EX_VPT_GIVE: goto BODY_VPT_GIVE;
EX_VPT_GET: goto BODY_VPT_GET;
EX_ADPT_GET: goto BODY_ADPT_GET;
EX_APT_GIVE: goto BODY_APT_GIVE;
EX_APT_GET: goto BODY_APT_GET;
EX_NUM_DEAL: goto BODY_NUM_DEAL;
EX_NUM: goto BODY_NUM;
EX_END: goto BODY_END;
EX_POP: goto BODY_POP;
EX_INIT:
 check_memory();
 memset(e,0,18);
 ev=i=j=k=f=tv=sv=0;
 onum=0;
 goto EX_START;
 while(1)
 {
BODY_START:
   if(((cmd <= (V_POINT + P_UNI_A))))
   {
    if(((cmd <= PART_VAR)))
    {
     j=cmd;
     cmd=mark();
     goto EX_VAR_DEAL;
     continue;
    }
    if(((cmd <= PART_ARR)))
    {
     if(((ch(0) != 91)))
     {
      if(((cmd == GLOB_ARR)))goto EX_NUM_DEAL;else goto EX_ADD_GET;
      continue;
     }
     advance(1);
     memcpy(e,cv,18);
     j=cmd;
     sv=(sv + 1);
     cmd=index_into(e);i=idx_count;
     if(((i == e.d[0])))
     {
      if(((e.b > 1)))
      {
       emit((74 | (e.b << 7)),3);
      }
      if(onum)
      {
       k=ostack[onum-1][1];
       if((((k == 30) || (k == 29))))
       {
        goto EX_ARR_GIVE;
        continue;
       }
       if(((k == 20)))
       {
        onum--;
        emit(((j + 19) | (e.v << 8)),3);
        goto EX_POP;
        continue;
       }
       if((((k == 54)) && ((ol == 9))))
       {
        goto EX_ARR_GET;
        continue;
       }
      }
      if((((ol == 9) || (ol == 2))))goto EX_ARR_GIVE;else goto EX_ARR_GET;
      continue;
     }
     for(k=(i + 1);k<e.d[0];k++)
     {
      e.d[i]=(e.d[i] * e.d[k]);
     }
     move_code((-2));
     emit((e.d[i] * e.b),2);
     emit(((j + 19) | (e.v << 8)),3);
     goto EX_POP;
     continue;
    }
    if((((cmd <= P_UNI_A)) || ((cmd >= (V_POINT + G_STU_V)))))
    {
     j=(cmd & 1);
     if(((!((ch(0) == 46) || (ch(0) == 91)))))
     {
      cv.v=(cv.v & 65535);
      if(((cmd >= (V_POINT + G_STU_V))))
      {
       goto EX_ADPT_GET;
      }
      else
      {
       if(j)
       {
        goto EX_ADD_GET;
       }
       else
       {
        goto EX_NUM_DEAL;
       }
      }
      continue;
     }
     memcpy(e,cv,18);
     ev=e.v;
     e.v=f=0;
     tv=sv;
     goto EX_STU_LOOP;
     continue;
    }
    if(((cmd <= (V_POINT + PART_VAR))))
    {
     j=(cmd & 1);
     cmd=mark();
     goto EX_VPT_DEAL;
     continue;
    }
    j=(cmd & 1);
    if(((ch(0) != 91)))
    {
     goto EX_ADPT_GET;
     continue;
    }
    advance(1);
    memcpy(e,cv,18);
    sv=(sv + 1);
    cmd=index_into(e);i=idx_count;
    if(((i == e.d[0])))
    {
     if(((e.b > 1)))
     {
      emit((74 | (e.b << 7)),3);
     }
     if(onum)
     {
      k=ostack[onum-1][1];
      if((((k == 30) || (k == 29))))
      {
       goto EX_APT_GIVE;
       continue;
      }
      if(((k == 20)))
      {
       onum--;
       emit((((j * 10) + 5) | (e.v << 8)),3);
       emit(33,1);
       goto EX_POP;
       continue;
      }
      if((((k == 54)) && ((ol == 9))))
      {
       goto EX_APT_GET;
       continue;
      }
     }
     if((((ol == 9) || (ol == 2))))goto EX_APT_GIVE;else goto EX_APT_GET;
     continue;
    }
    for(k=(i + 1);k<e.d[0];k++)
    {
     e.d[i]=(e.d[i] * e.d[k]);
    }
    move_code((-2));
    emit((e.d[i] * e.b),2);
    emit((((j * 10) + 5) | (e.v << 8)),3);
    emit(33,1);
    emit(23,3);
    goto EX_POP;
    continue;
   }
   if(((cmd == NUMBER)))
   {
    goto EX_NUM_DEAL;
    continue;
   }
   if((((cmd == LVM_SUB) || (cmd == LVM_FUN))))
   {
    memcpy(e,cv,18);
    i=0;
    advance(1);
    if(((ch(0) != 41)))
    {
     while(1)
     {
      expression(mark());
      i=(i + 1);
      if(((in[(ip - 1)] != 44)))
      {
       break;
      }
     }
    }
    else
    {
     advance(1);
    }
    if((((e.d[1] != i)) && ((!((e.v == 184) || (e.v == 130))))))
    {
     fail("表达式不完整");
    }
    if(((cmd == LVM_FUN)))
    {
     if((((e.v == 184) || (e.v == 130))))
     {
      emit(1,1);
      emit(i,1);
     }
     else if((e.v&255)==211)            // System.Name: its number, then System
     {
      emit(1,1);
      emit(e.v>>8,1);
     }
     emit(e.v,1);
    }
    else
    {
     emit(61,1);
     if(e.v)
     {
      emit(e.v,3);
     }
     else
     {
      sav_jmp((e.d[0] + (JP_SUB << 13)),offset);
      emit(0,3);
     }
    }
    if(e.b)
    {
     sv=(sv + 1);
    }
    hp=(hp + (choose(e.b,1,0) - i));
    cmd=mark();
    goto EX_POP;
    continue;
   }
   if(((cmd == LVM_SIGN)))
   {
    c=oc;
    if((((c == 42) || (c == 34) || (c == 35))))
    {
     before=in[ip-2];
     if(((!(isalnum(before) || (((before == 95) || (before == 93) || (before == 41))))) || (!sv)))
     {
      if(((c == 34)))
      {
       if(isdigit(ch(0)))
       {
        cv.v=(-num_get());
        goto EX_NUM_DEAL;
        continue;
       }
       oc=28;
      }
      else
      {
       if(((c == 35)))
       {
        oc=20;
       }
       else
       {
        oc=54;
       }
      }
      ol=2;
     }
    }
    while((onum && ((sv >= 2))))
    {
     onum--;tlevel=ostack[onum][0];tcode=ostack[onum][1];
     if(((tlevel == 9)))
     {
      tlevel=10;
     }
     if(((tlevel <= ol)))
     {
      emit(tcode,1);
      sv=(sv - 1);
      hp=(hp - 1);
     }
     else
     {
      if(onum>=40)fail("表达式太复杂");
      ostack[onum][0]=tlevel;ostack[onum][1]=tcode;onum++;
      break;
     }
    }
    if(onum>=40)fail("表达式太复杂");
    ostack[onum][0]=ol;ostack[onum][1]=oc;onum++;
    goto EX_END;
    continue;
   }
   if(((cmd == L_S_BRAC)))
   {
    expression(mark());
    sv=(sv + 1);
    cmd=mark();
    goto EX_POP;
    continue;
   }
   if(((R_M_BRAC <= cmd) && (cmd <= R_B_BRAC)))
   {
    while((onum && ((sv > 1))))
    {
     if(((ostack[onum-1][0] <= ol)))
     {
      onum--;tlevel=ostack[onum][0];tcode=ostack[onum][1];
      emit(tcode,1);
      if(((tlevel != 2)))
      {
       sv=(sv - 1);
       hp=(hp - 1);
      }
     }
     else
     {
      break;
     }
    }
    if((hp && ((cmd == LVM_SEMI))))
    {
     hp=0;
     emit(56,1);
    }
    if((onum || ((sv > 1))))
    {
     fail("表达式不完整");
    }
    return;
   }
   if(((cmd == STRING)))
   {
    emit(13,1);
    while(((ch(0) != 34)))
    {
     c=ch(0);
     if(((c == 92)))
     {
      advance(1);
      c=unescape(ch(0));
     }
     emit(c,1);
     advance(1);
    }
    emit(0,1);
    advance(1);
    hp=(hp + 1);
    sv=(sv + 1);
    goto EX_END;
    continue;
   }
   if(((cmd == LVM_SIZE)))
   {
    advance(1);
    str_get();
    advance(1);
    v=chk_byte(cv.n);
    if(((v > 4)))
    {
     str_get();
     advance(1);
     if(seek_var())
     {
      fail("表达式不完整");
     }
     v=cv.b;
    }
    else
    {
     if(((v < 0)))
     {
      if(seek_var())
      {
       fail("表达式不完整");
      }
      v=choose((((cv.t == GLOB_ARR) || (cv.t == PART_ARR))),(cv.d[cv.d[0]] * cv.b),cv.b);
     }
    }
    cv.v=v;
    goto EX_NUM_DEAL;
    continue;
   }
   if((((LVM_TEXT <= cmd) && (cmd <= LVM_GBUF)) && (((cmd == LVM_TEXT) || (cmd == LVM_GRAPH) || (cmd == LVM_GBUF)))))
   {
    emit((cmd - _LVM_T),1);
    sv=(sv + 1);
    hp=(hp + 1);
    goto EX_END;
    continue;
   }
   if(((cmd != LVM_NULL)))
   {
    fail("表达式不完整");
   }
   goto EX_END;
   continue;

BODY_VAR_DEAL:
   hp=(hp + 1);
   sv=(sv + 1);
   if(onum)
   {
    k=ostack[onum-1][1];
    if((((k == 30) || (k == 29))))
    {
     goto EX_VAR_GIVE;
     continue;
    }
    if(((k == 20)))
    {
     onum--;
     emit((((j * 23) + 2) | (cv.v << 8)),3);
     goto EX_POP;
     continue;
    }
    if((((k == 54)) && ((ol == 9))))
    {
     goto EX_VAR_GET;
     continue;
    }
   }
   if((((ol == 9) || (ol == 2))))goto EX_VAR_GIVE;else goto EX_VAR_GET;
   continue;

BODY_VAR_GIVE:
   emit(3,1);
   emit(((cv.v | (cv.b << 16)) | (j << 23)),4);
   if(((ol == 2)))
   {
    emit(oc,1);
    cmd=mark();
   }
   goto EX_POP;
   continue;

BODY_VAR_GET:
   emit(((((cv.b >> 1) + (j * 10)) + 4) | (cv.v << 8)),3);
   goto EX_POP;
   continue;

BODY_ADD_GET:
   hp=(hp + 1);
   sv=(sv + 1);
   emit((25 | (cv.v << 8)),3);
   cmd=mark();
   goto EX_POP;
   continue;

BODY_ARR_GIVE:
   emit(((((e.b >> 1) + (j * 10)) - 30) | (e.v << 8)),3);
   if(((ol == 2)))
   {
    emit(oc,1);
    cmd=mark();
   }
   goto EX_POP;
   continue;

BODY_ARR_GET:
   emit(((((e.b >> 1) + (j * 10)) - 33) | (e.v << 8)),3);
   goto EX_POP;
   continue;

BODY_STU_LOOP:
   if(((e.t >= V_POINT)))
   {
    f=(f | 1);
    if((((!((ch(0) == 46) || (ch(0) == 91)))) && onum && (!i) && ((ostack[onum-1][1] == 20))))
    {
     onum--;
     e.b=2;
     e.t=PART_VAR;
     goto EX_SPT_START;
     continue;
    }
    if(((sv == tv)))
    {
     hp=(hp + 1);
     sv=(sv + 1);
     emit(((j * 10) + 5),1);
    }
    else
    {
     emit(8,1);
    }
    emit(ev,2);
    ev=(ev & 4294901760);
    e.t=(e.t - V_POINT);
   }
   goto EX_SPT_START;
   continue;

BODY_SPT_START:
   cmd=mark();
   i=0;
   if(((cmd == L_M_BRAC)))
   {
    cmd=index_into(e);i=idx_count;
    sv=(sv + 1);
    if(((i == e.d[0])))
    {
     if(((e.t <= PART_ARR)))
     {
      if(((e.b > 1)))
      {
       emit((74 | (e.b << 7)),3);
      }
     }
     else
     {
      if(e.b)
      {
       emit((71 | (e.b << 8)),3);
      }
     }
     i=2;
    }
    else
    {
     for(k=(i + 1);k<e.d[0];k++)
     {
      e.d[i]=(e.d[i] * e.d[k]);
     }
     move_code((-2));
     emit((e.d[i] * e.b),2);
     i=1;
    }
   }
   while(((sv > (tv + 1))))
   {
    emit(33,1);
    sv=(sv - 1);
    hp=(hp - 1);
   }
   if(((cmd == POINT)))
   {
    str_get();
    k=strlen(cv.n);cv.n[k]=(ev>>16)&255;cv.n[k+1]=0;
    if(seek_var())
    {
     fail("表达式不完整");
    }
    ev=((ev & 65535) + cv.v);
    memcpy(e,cv,18);
    goto EX_STU_LOOP;
    continue;
   }
   if((((sv == tv)) && ((e.t <= PART_VAR))))
   {
    cv.b=e.b;
    cv.v=(ev & 65535);
    if(amp_before())
    {
     if(onum>=40)fail("表达式太复杂");
     ostack[onum][0]=2;ostack[onum][1]=20;onum++;
    }
    goto EX_VAR_DEAL;
    continue;
   }
   if((((e.t <= PART_VAR)) || (((i == 2)) && ((e.t <= PART_ARR)))))
   {
    if(f)
    {
     j=0;
    }
    if(onum)
    {
     k=ostack[onum-1][1];
     if((((k == 30) || (k == 29))))
     {
      goto EX_STU_GIVE;
      continue;
     }
     if(((k == 20)))
     {
      onum--;
      emit((choose(f,69,(j + 23)) | (ev << 8)),3);
      goto EX_POP;
      continue;
     }
     if((((k == 54)) && ((ol == 9))))
     {
      goto EX_STU_GET;
      continue;
     }
    }
    if((((ol == 9) || (ol == 2))))goto EX_STU_GIVE;else goto EX_STU_GET;
    continue;
   }
   if(i)
   {
    emit(choose((f || (!j)),69,24),1);
   }
   else
   {
    if(((sv == tv)))
    {
     hp=(hp + 1);
     sv=(sv + 1);
     emit(((j * 23) + 2),1);
    }
    else
    {
     emit(69,1);
    }
   }
   emit(ev,2);
   goto EX_POP;
   continue;

BODY_STU_GIVE:
   if((f && ((e.b == 1))))
   {
    emit((69 | (ev << 8)),3);
    emit(55,1);
   }
   else
   {
    emit(((((e.b >> 1) + (j * 10)) + 10) | (ev << 8)),3);
   }
   if(((ol == 2)))
   {
    emit(oc,1);
    cmd=mark();
   }
   goto EX_POP;
   continue;

BODY_STU_GET:
   if((f && ((e.b == 1))))
   {
    emit((69 | (ev << 8)),3);
    emit(54,1);
   }
   else
   {
    emit(((((e.b >> 1) + (j * 10)) + 7) | (ev << 8)),3);
   }
   goto EX_POP;
   continue;

BODY_VPT_DEAL:
   hp=(hp + 1);
   sv=(sv + 1);
   if(onum)
   {
    k=ostack[onum-1][1];
    if((((k == 30) || (k == 29))))
    {
     goto EX_VPT_GIVE;
     continue;
    }
    if(((k == 20)))
    {
     onum--;
     if(amp_before())
     {
      if(onum>=40)fail("表达式太复杂");
      ostack[onum][0]=2;ostack[onum][1]=20;onum++;
     }
     hp=(hp - 1);
     sv=(sv - 1);
     cv.b=2;
     goto EX_VAR_DEAL;
     continue;
    }
    if((((k == 54)) && ((ol == 9))))
    {
     goto EX_VPT_GET;
     continue;
    }
   }
   if((((ol == 9) || (ol == 2))))goto EX_VPT_GIVE;else goto EX_VPT_GET;
   continue;

BODY_VPT_GIVE:
   emit((((j * 10) + 5) | (cv.v << 8)),3);
   if(((cv.b == 1)))
   {
    emit(55,1);
   }
   else
   {
    emit(((cv.b >> 1) + 10),3);
   }
   if(((ol == 2)))
   {
    emit(oc,1);
    cmd=mark();
   }
   goto EX_POP;
   continue;

BODY_VPT_GET:
   emit((((j * 10) + 5) | (cv.v << 8)),3);
   if(((cv.b == 1)))
   {
    emit(54,1);
   }
   else
   {
    emit(((cv.b >> 1) + 7),3);
   }
   goto EX_POP;
   continue;

BODY_ADPT_GET:
   cmd=mark();
   if((onum && ((ostack[onum-1][1] == 20))))
   {
    onum--;
    if(amp_before())
    {
     if(onum>=40)fail("表达式太复杂");
     ostack[onum][0]=2;ostack[onum][1]=20;onum++;
    }
    cv.b=2;
    goto EX_VAR_DEAL;
    continue;
   }
   hp=(hp + 1);
   sv=(sv + 1);
   emit((((j * 10) + 5) | (cv.v << 8)),3);
   goto EX_POP;
   continue;

BODY_APT_GIVE:
   emit((((j * 10) + 5) | (e.v << 8)),3);
   emit(33,1);
   if(((e.b == 1)))
   {
    emit(55,1);
   }
   else
   {
    emit(((e.b >> 1) + 10),3);
   }
   if(((ol == 2)))
   {
    emit(oc,1);
    cmd=mark();
   }
   goto EX_POP;
   continue;

BODY_APT_GET:
   emit((((j * 10) + 5) | (e.v << 8)),3);
   emit(33,1);
   if(((e.b == 1)))
   {
    emit(54,1);
   }
   else
   {
    emit(((e.b >> 1) + 7),3);
   }
   goto EX_POP;
   continue;

BODY_NUM_DEAL:
   v=cv.v;
   if((((v < (-32768))) || ((v >= 32768))))
   {
    emit(3,1);
    emit(v,4);
   }
   else
   {
    if(onum)
    {
     c=ostack[onum-1][1];
     if(((onum > sv)))
     {
      if(((c == 41)))
      {
       cv.v=choose(((cv.v == 0)),(-1),0);
       onum--;
      }
      else
      {
       if(((c == 37)))
       {
        cv.v=(~cv.v);
        onum--;
       }
      }
      goto EX_NUM;
      continue;
     }
     if(((c == 33)))
     {
      c=69;
     }
     else
     {
      if(((c == 34)))
      {
       c=70;
      }
      else
      {
       if(((42 <= c) && (c <= 52)))
       {
        c=choose(((c <= 47)),(c + 29),choose(((c == 48)),77,choose(((c <= 50)),(130 - c),(c + 27))));
       }
       else
       {
        goto EX_NUM;
        continue;
       }
      }
     }
     ev2=cv.v;
     cmd=mark();
     if(((ol < ostack[onum-1][0])))
     {
      if((ev2 >> 8))
      {
       emit((2 | (ev2 << 8)),3);
      }
      else
      {
       emit((1 | (ev2 << 8)),2);
      }
      hp=(hp + 1);
      sv=(sv + 1);
      goto EX_START;
      continue;
     }
     emit((c | (ev2 << 8)),3);
     onum--;
     goto EX_START;
     continue;
    }
    goto EX_NUM;
    continue;
   }
   hp=(hp + 1);
   sv=(sv + 1);
   cmd=mark();
   goto EX_POP;
   continue;

BODY_NUM:
   v=cv.v;
   if((v >> 8))
   {
    emit((2 | (v << 8)),3);
   }
   else
   {
    emit((1 | (v << 8)),2);
   }
   hp=(hp + 1);
   sv=(sv + 1);
   cmd=mark();
   goto EX_POP;
   continue;

BODY_END:
   cmd=mark();
   goto EX_START;
   continue;

BODY_POP:
   while(onum)
   {
    onum--;tlevel=ostack[onum][0];tcode=ostack[onum][1];
    k=tcode;
    if(((tlevel == 2)))
    {
     if(((k == 54)))
     {
      if(((ol == 9)))
      {
       k=55;
      }
      else
      {
       if(((cmd == R_S_BRAC)))
       {
        if(((((ch(0) == 43)) && ((ch(1) == 43))) || (((ch(0) == 45)) && ((ch(1) == 45)))))
        {
         k=55;
        }
       }
       else
       {
        if((onum && (((ostack[onum-1][1] == 29) || (ostack[onum-1][1] == 30)))))
        {
         k=55;
        }
       }
      }
     }
     else
     {
      if(((k == 20)))
      {
       continue;
      }
     }
     emit(k,1);
    }
    else
    {
     if(onum>=40)fail("表达式太复杂");
     ostack[onum][0]=tlevel;ostack[onum][1]=tcode;onum++;
     break;
    }
   }
   goto EX_START;
   continue;

  fail("表达式不完整");
 }
}
void take_or_fail()
{if(hp){hp=0;emit(56,1);}else fail("条件没有值");}
void fun_deal()
{int dp,cmd,t,kind,restart;long step_jump,first;
 check_memory();
 dp=jp_j;
 for(;;)
  {cmd=mark();
   if(cmd<=LVM_SEMI){expression(cmd);if(hp)fail("栈中有多余的值");}
   else if(cmd==LVM_IF || cmd==LVM_WHILE || cmd==LVM_DO || cmd==LVM_FOR)
    {jp_j++;if(jp_j>=80)fail("语句嵌套太深");jp_f[jp_j]=cmd;
     if(cmd==LVM_IF)
      {advance(1);expression(mark());take_or_fail();sav_jmp(jp_j+(JP_IF<<13),offset+1);emit(57,4);}
     else if(cmd==LVM_WHILE || cmd==LVM_DO)
      {if(jp_i>=8)fail("循环嵌套太深");jp_t[jp_i]=offset;jp_i++;
       if(cmd==LVM_DO){if(ch(0)==32)advance(1);}
       else {advance(1);expression(mark());take_or_fail();sav_jmp(jp_j+(JP_WHILE<<13),offset+1);emit(57,4);}
      }
     else
      {advance(1);expression(mark());if(jp_i>=8)fail("循环嵌套太深");jp_t[jp_i]=offset;jp_i++;step_jump=0;
       if(ch(0)!=59){expression(mark());cmd=0;sav_jmp(jp_j+(JP_FOR<<13),offset+1);emit(57,4);}
       else advance(1);
       if(ch(0)!=41)
        {step_jump=offset+1;emit(59,4);jp_i--;first=jp_t[jp_i];jp_t[jp_i]=offset;jp_i++;
         expression(mark());take_or_fail();if(cmd==0){emit(59,1);emit(first,3);}
        }
       else advance(1);
       if(step_jump)patch(step_jump,offset,3);
      }
     continue;
    }
   else if(cmd==R_B_BRAC)return;
   else if(cmd==L_B_BRAC)fun_deal();
   else if(cmd==LVM_BRK)
    {if(jp_i==0)fail("break不在循环内");sav_jmp(jp_i+(JP_BRK<<13),offset+1);emit(59,4);advance(1);}
   else if(cmd==LVM_CONT)
    {t=jp_j;while(jp_f[t]<=LVM_ELSE && t)t--;
     if(jp_f[t]==LVM_DO){sav_jmp(jp_i+(JP_CONT<<13),offset+1);emit(59,4);}
     else if(jp_i){emit(59,1);emit(jp_t[jp_i-1],3);}
     else fail("continue不在循环内");advance(1);
    }
   else if(cmd==LVM_GOTO)
    {advance(1);cv.v=0;str_get();
     if(seek_var())
      {cv.t=LVM_LABEL;cv.v=0;memset(cv.d,0,10);cv.d[0]=ln;ln++;sav_var();
       sav_jmp(cv.d[0]+(JP_LABEL<<13),offset+1);emit(59,4);
      }
     else if(cv.v==0){sav_jmp(cv.d[0]+(JP_LABEL<<13),offset+1);emit(59,4);}
     else {emit(59,1);emit(cv.v,3);}advance(1);
    }
   else if(cmd==LVM_RET)
    {if(sub)
      {if(ch(0)==59)fail("return没有值");if(ch(0)==32)advance(1);expression(mark());
       if(hp==0){advance(-1);if(codebuf[code_n-1]!=56)fail("return没有值");move_code(-1);}
       hp=0;emit(63,1);
      }
     else if(ch(0)==59){if(ma)emit(64,1);else emit(63,1);}
     else fail("void函数返回了值");advance(1);
    }
   else if(cmd!=LVM_NULL)fail("不是语句");
   restart=0;
   while(jp_j>dp)
    {kind=jp_f[jp_j];
     if(kind<=LVM_ELSE)
      {if(ch(0)==101)
        {str_get();
         if(strcmp(cv.n,"else")==0 && kind!=LVM_ELSE)
          {seek_jmp(jp_j+(JP_IF<<13),4);sav_jmp(jp_j+(JP_IF<<13),offset+1);emit(59,4);
           if(ch(0)==32)advance(1);jp_f[jp_j]=LVM_ELSE;restart=1;break;
          }
         advance(-strlen(cv.n));
        }
       seek_jmp(jp_j+(JP_IF<<13),0);
      }
     else
      {if(kind<=LVM_WHILE)
        {emit(59,1);jp_i--;emit(jp_t[jp_i],3);
         if(kind==LVM_FOR)t=JP_FOR;else t=JP_WHILE;seek_jmp(jp_j+(t<<13),0);
        }
       else
        {while(seek_jmp(jp_i+(JP_CONT<<13),0)){}
         mark();advance(1);expression(mark());take_or_fail();emit(58,1);jp_i--;emit(jp_t[jp_i],3);
        }
       while(seek_jmp(jp_i+(JP_BRK<<13)+1,0)){}
      }
     jp_j--;
    }
   if(restart)continue;
  }
}

// Materialise a region of the journal. Later records replace earlier bytes in this block.
// Three handles suffice: journal, final output, and the input during compilation.
// The symbol pool is free now. Index each journal record once, so later chunks need no
// repeated file scans. If an unusually large journal fills it, fall back to scanning it.
void index_journal()
{long pos;int n;
 top=0;rewind(journal);
 for(;;)
  {if(fread(record,1,6,journal)!=6)break;
   if(top>=POOL_SIZE/10){top=-1;return;}
   memcpy(pool+10*top,record,4);pos=ftell(journal);
   memcpy(pool+10*top+4,&pos,4);memcpy(pool+10*top+8,record+4,2);
   memcpy(&n,record+4,2);fseek(journal,n,1);top++;
  }
}
void copy_region(long region,long size)
{long at,pos,where,skip,start,end;int n,want,count,dest,k;
 at=0;
 while(at<size)
  {want=CODE_ROOM;if(size-at<want)want=size-at;memset(codebuf,0,want);
   if(top<0)rewind(journal);
   k=0;
   for(;;)
    {if(top<0)
      {if(fread(record,1,6,journal)!=6)break;
       memcpy(&pos,record,4);memcpy(&n,record+4,2);where=ftell(journal);
      }
     else
      {if(k>=top)break;
       memcpy(&pos,pool+10*k,4);memcpy(&where,pool+10*k+4,4);memcpy(&n,pool+10*k+8,2);k++;
      }
     skip=n;start=pos;end=pos+n;
     if(start<region+at)start=region+at;
     if(end>region+at+want)end=region+at+want;
     if(start<end)
      {fseek(journal,where+start-pos,0);count=end-start;dest=start-region-at;
       if(fread(codebuf+dest,1,count,journal)!=count)fail("代码文件不完整");skip=pos+n-end;
      }
     if(top<0 && skip)fseek(journal,skip,1);
    }
   if(fwrite(codebuf,1,want,outfp)!=want)fail("写不了程序");at=at+want;
  }
}
void compile_file(char &path[],char &to[])
{int k;long v,mainpos;
 compiling=1;progress=0;
 top=0;mn=0;gn=0;gtop=0;local_scope=0;
 memset(firsts,0,256);memset(cv,0,146);
 add[0]=8192;add[1]=5;add[2]=0;add[3]=0;
 scope=0;hp=0;fn=0;ln=0;sn=0;ts=0;sf=0;la=0;mai=0;ma=0;sub=0;ary=0;
 jp_j=0;jp_i=0;jp_var=0;jp_sub=0;jumps=0;
 offset=0;late_size=0;code_n=0;late=0;
 journal=fopen("/LAVA/lavac.code","w");if(journal==0)fail("写不了临时文件");
 source(path);
 emit(307642700,4);for(k=0;k<12;k++)emit(0,1);
 for(;;)
  {scope=VGLOBOLE;add[VPART]=5;fun_deal();patch(jp_sub,add[VPART],2);
   if(sub)emit(1,2);if(ma)emit(64,1);else emit(63,1);
   local_scope=0;mn=gn;top=gtop;ln=0;sn=ts;
   for(k=0;k<jumps;k++)if((jumpkind[k]>>13)!=JP_SUB)fail("跳转标号没有定义");
   if(ch(0)==0)break;
  }
 if(jumps)fail("函数没有定义");if(mai==0)fail("没有main");
 if(add[VGLOBOLE]>0x7800)fail("全局变量太多");
 patch(jp_var,add[VGLOBOLE],2);
 if(la){v=offset-ary;patch(5,128-((v+254)>>8),1);patch(6,ary+17,2);}
 if(late_size)
  {patch(jp_var+3,offset,3);strcpy(cv.n,"main");seek_var();mainpos=cv.v;}
 emit_flush();fclose(journal);journal=0;
 if(infp){fclose(infp);infp=0;}
 journal=fopen("/LAVA/lavac.code","r");if(journal==0)fail("打不开代码文件");
 outfp=fopen(to,"w");if(outfp==0)fail("写不了程序");
 if(interactive)printf("\n写入程序...\n");
 index_journal();
 copy_region(0,offset);
 if(late_size)
  {copy_region(4194304,late_size);v=(mainpos<<8)|59;fwrite(&v,1,4,outfp);}
 fclose(outfp);outfp=0;fclose(journal);journal=0;compiling=0;
 // Done: the working files go, to give their room back (a failed compile keeps them: the
 // editor finds an error's line through lavac.map).
 DeleteFile("/LAVA/lavac.code");DeleteFile("/LAVA/lavac.i");DeleteFile("/LAVA/lavac.map");
}

int read_line(char fp, char &s[])       // a line of the file into s; whether there was one
{int k, c;
 k = 0;
 for (;;)
  {c = getc(fp);
   if (c == -1 || c == 10 || c == 13) break;
   if (k < WORD_MOST - 1) {s[k] = c; k++;}
  }
 s[k] = 0;
 return k > 0 || c != -1;
}

// The program compiled from source from: /LAVA/ and the source's name, its extension made .lav
// (to 12 bytes before it, a character not split). run.lav instead if that would be the
// compiler or the editor, which may be running and are read from their files as they run, or
// the source itself, or no name.
void lav_out(char &from[],char &to[])
{int k,b,e;
 b=0;for(k=0;from[k];k++)if(from[k]==47)b=k+1;
 e=k;for(k=b;from[k];k++)if(from[k]==46)e=k;
 k=b;
 while(k<e)
  {if(from[k]&128){if(k+2-b>12)break;k=k+2;}
   else{if(k+1-b>12)break;k++;}
  }
 strcpy(to,"/LAVA/");memcpy(to+6,from+b,k-b);to[6+k-b]=0;strcat(to,".lav");
 if(k==b||strcmp(to,"/LAVA/lavac.lav")==0||strcmp(to,"/LAVA/lavaedit.lav")==0||strcmp(to,from)==0)
  strcpy(to,"/LAVA/run.lav");
}

// The front end uses the interpreter's file chooser. Keep the folder path while the compiler
// changes folders for scratch files. A successful child returns here through Exec.
void front_end()
{int k,last,r;char job;
 interactive=1;WholeScreen(1);strcpy(browse,"/LavaData/");
 if(ChDir(browse)==0){MakeDir("/LavaData");ChDir(browse);}
 for(;;)
  {ChDir(browse);
   if(FileList(name)==0)return;
   if(ChDir(name))
    {if(strcmp(name,"..")==0)
      {last=-1;for(k=0;browse[k+1];k++)if(browse[k]==47)last=k;
       if(last>=0)browse[last+1]=0;
      }
     else if(strcmp(name,".")!=0)
      {if(strlen(browse)+strlen(name)+2>=WORD_MOST)fail("路径太长");strcat(browse,name);strcat(browse,"/");}
     continue;
    }
   if(strlen(browse)+strlen(name)+1>=WORD_MOST)fail("路径太长");
   strcpy(src,browse);strcat(src,name);
   WholeScreen(1);printf("%s\n输入:编译 下页:编辑\n跳出:返回\n",src);
   r=getchar();
   if(r==14)
    {if(strlen(src)>=64){printf("编辑路径超过63字节");getchar();continue;}
     job=fopen("/LAVA/edit.job","w");if(job==0)fail("写不了编辑任务");
     fwrite(src,1,strlen(src),job);fwrite("\n",1,1,job);fclose(job);
     r=Exec("/LAVA/lavaedit.lav",0,0);
     if(r==-1){WholeScreen(1);printf("请安装lavaedit.lav");getchar();}
     continue;
    }
   if(r!=13)continue;
   printf("预处理...\n");
   preprocess(src,"/LAVA/lavac.i");
   printf("编译...\n");lav_out(src,dst);compile_file("/LAVA/lavac.i",dst);
   printf("完成: %s\n输入:运行 跳出:返回\n",dst);
   if(getchar()==13)
    {r=Exec(dst,0,0);WholeScreen(1);printf("退出码: %d\n",r);getchar();}
  }
}
void main()                             // Close the job list while processing a source: only
{char job; long at;                     // three files can be open together.
 classes();
 job=fopen("lavac.job","r");
 if(job==0){front_end();return;}
 fclose(job);
 at=0;
 for(;;)
  {job=fopen("/LAVA/lavac.job","r");
   if(job==0)fail("没有lavac.job");
   fseek(job,at,0);
   if(!read_line(job,src))break;
   if(!read_line(job,dst))break;
   at=ftell(job);fclose(job);
   if(src[0]==0)continue;
   printf("%s\n",src);
   if(strlen(dst)>2 && strcmp(dst+strlen(dst)-2,".i")==0)preprocess(src,dst);
   else {preprocess(src,"/LAVA/lavac.i");compile_file("/LAVA/lavac.i",dst);}
   ChDir("/LAVA");
  }
 fclose(job);
}
