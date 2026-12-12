// Whole-screen source editor for the GP160. Build with lavac.py, or with lavac on the GP160.
// A piece table refers to an immutable source copy and an append-only file of inserted bytes.
// Saving writes a merged file first, then backs up the source before replacing it.
#define PIECES 192
#define CACHE 1024
#define ROWS 9
#define COLS 26
#define PATH_SIZE 64

struct Piece {long start,length;char file;};
struct Piece pieces[PIECES];
struct Piece work[PIECES];
struct Piece undo[PIECES];
// Clipboard ranges share the immutable base and append-only insertion log.
struct Piece clip[PIECES];
int clip_count;
long clip_size,clip_lines;
int selecting,review_mode;
long anchor,sel_from,sel_to;
int marked_left[ROWS],marked_right[ROWS],marked_rows;
char replacement[64];
int stream_count;
int piece_count,work_count,undo_count,undo_valid;
long size,cursor,view,line_number;
long undo_size,undo_cursor,undo_view,undo_line;
long revision,saved_revision,serial,undo_revision;
long add_size,disk_size,header_size;
char pending[CACHE];
int pending_count;
char basefp,addfp;
char cache[CACHE+1];
long cache_start;
int cache_count;
int hint;
long hint_start;
char path[PATH_SIZE];
char browse[PATH_SIZE];
char filename[17];
char message[128];
char title[128];
char input[128];
char pattern[64];
char rowtext[28];
char copybuf[CACHE];
char eol[3];
int eol_size,input_mode;
long rows[ROWS+1],next_row,hit_position;
long render_start[ROWS],render_end[ROWS];
char render_valid[ROWS];
int cursor_row,cursor_col;
char screen_rows[ROWS*28],old_rows[ROWS*28];
char old_title[128];
int screen_valid,old_cursor_row,old_cursor_col,old_input_mode;
long edit_end,edit_revision,frame_revision;
int edit_piece;

void note(char &text[]) {strcpy(message,text);}
void invalidate() {cache_count=0;hint=0;hint_start=0;}
int dirty() {return revision!=saved_revision;}
int selection()
{sel_from=cursor;sel_to=cursor;
 if(selecting){if(anchor<cursor)sel_from=anchor;else sel_to=anchor;}
 return sel_from<sel_to;
}
void mark_text()
{if(selecting)selecting=0;else{anchor=cursor;selecting=1;}}
void move_cursor(long to);
void select_all() {anchor=size;selecting=1;cursor=0;line_number=1;view=0;}
int flush_add()
{int n;
 if(pending_count==0)return 1;
 if(ftell(addfp)!=disk_size){if(fseek(addfp,disk_size,0)<0)return 0;}
 n=fwrite(pending,1,pending_count,addfp);
 if(n>0){disk_size=disk_size+n;pending_count=pending_count-n;memmove(pending,pending+n,pending_count);}
 if(pending_count){note("插入文件写入失败");return 0;}
 return 1;
}
void close_text()
{if(basefp){fclose(basefp);basefp=0;}if(addfp){fclose(addfp);addfp=0;}}
int copy_file(char &from[],char &to[]);
int reopen_text()
{char fp;int n;
 // Keep an insertion file opened by create. A reopened file can be read or added to, not both
 // (the system opens a file to read or to write). Rebuild it forwards, with no writes to earlier positions.
 if(copy_file("/LAVA/edit.add","/LAVA/edit.hold")==0){note("保留插入文件失败");return 0;}
 fp=fopen("/LAVA/edit.hold","r");addfp=fopen("/LAVA/edit.add","w+");
 if(fp==0 || addfp==0){if(fp)fclose(fp);close_text();note("重开插入文件失败");return 0;}
 for(;;)
  {n=fread(copybuf,1,CACHE,fp);if(n<=0)break;
   if(fwrite(copybuf,1,n,addfp)!=n){fclose(fp);close_text();note("恢复插入文件失败");return 0;}}
 fclose(fp);DeleteFile("/LAVA/edit.hold");
 basefp=fopen("/LAVA/edit.base","r");
 invalidate();
 if(basefp==0 || addfp==0){note("打不开编辑临时文件");return 0;}
 return 1;
}
int copy_file(char &from[],char &to[])
{char a,b;int n,ok;
 if(strcmp(from,to)==0)return 0;
 a=fopen(from,"r");if(a==0)return 0;
 b=fopen(to,"w");if(b==0){fclose(a);return 0;}
 ok=1;
 for(;;)
  {n=fread(copybuf,1,CACHE,a);if(n<=0)break;
   if(fwrite(copybuf,1,n,b)!=n){ok=0;break;}
  }
 fclose(a);fclose(b);return ok;
}
int open_text(int allow_new)
{char fp;long n;int c,exists,k;
 for(k=0;path[k];k++)title[k]=tolower(path[k]);title[k]=0;
 if(strstr(title,"/lava/edit.")==title){note("此名称用于编辑临时文件");return 0;}
 close_text();
 fp=fopen(path,"r");exists=fp!=0;
 if(fp)
  {fclose(fp);if(copy_file(path,"/LAVA/edit.base")==0){note("读入源文件失败");return 0;}}
 else
  {if(allow_new==0){note("打不开源文件");return 0;}
   fp=fopen("/LAVA/edit.base","w");if(fp==0){note("写不了临时文件");return 0;}fclose(fp);
  }
 basefp=fopen("/LAVA/edit.base","r");
 addfp=fopen("/LAVA/edit.add","w+");
 if(basefp==0 || addfp==0){note("写不了临时文件");close_text();return 0;}
 fseek(basefp,0,2);n=ftell(basefp);rewind(basefp);c=getc(basefp);
 header_size=0;if(c==0)header_size=24;
 if(n<header_size){note("文本文件头不完整");close_text();return 0;}
 size=n-header_size;piece_count=0;
 if(size){pieces[0].start=header_size;pieces[0].length=size;pieces[0].file=0;piece_count=1;}
 clip_count=0;clip_size=0;selecting=0;marked_rows=0;edit_revision=-1;frame_revision=-1;
 cursor=0;view=0;line_number=1;add_size=0;disk_size=0;pending_count=0;screen_valid=0;memset(render_valid,0,ROWS);
 revision=0;saved_revision=0;if(exists==0)saved_revision=-1;serial=0;undo_valid=0;
 eol[0]=10;eol[1]=0;eol_size=1;
 // Preserve the first line-ending style. The scan is sequential and cached below.
 invalidate();return 1;
}
int byte_at(long pos)
{long at,local,n;char fp;
 if(pos<0 || pos>=size)return -1;
 if(pos>=cache_start && pos<cache_start+cache_count)return cache[pos-cache_start];
 // Leave room before the requested byte, so backward movement also hits the cache.
 cache_start=pos-CACHE/4;if(cache_start<0)cache_start=0;
 while(hint>0 && cache_start<hint_start){hint--;hint_start=hint_start-pieces[hint].length;}
 while(hint<piece_count && cache_start>=hint_start+pieces[hint].length)
  {hint_start=hint_start+pieces[hint].length;hint++;}
 if(hint>=piece_count)return -1;
 // Cache a document window across piece boundaries, including pending RAM insertions.
 cache_count=0;local=cache_start-hint_start;
 while(hint<piece_count && cache_count<CACHE)
  {at=pieces[hint].start+local;n=pieces[hint].length-local;
   if(n>CACHE-cache_count)n=CACHE-cache_count;
   if(pieces[hint].file && at>=disk_size)
    memcpy(cache+cache_count,pending+at-disk_size,n);
   else
    {if(pieces[hint].file){fp=addfp;if(at+n>disk_size)n=disk_size-at;}else fp=basefp;
     if(fseek(fp,at,0)<0){note("读取位置失败");return -1;}
     if(fread(cache+cache_count,1,n,fp)!=n){note("读取文件失败");return -1;}}
   cache_count=cache_count+n;local=local+n;
   if(local==pieces[hint].length){hint_start=hint_start+local;hint++;local=0;}
  }
 cache[cache_count]=0;
 return cache[pos-cache_start];
}
long next_break(long pos)
{long a,b,p;int c;
 p=pos;
 while(p<size)
  {c=byte_at(p);if(c<0)return size;
   a=strchr(cache+p-cache_start,13);b=strchr(cache+p-cache_start,10);
   if(a==0)a=b;else if(b && b<a)a=b;
   if(a)return cache_start+a-cache;
   if(cache_count==0)return size;p=cache_start+cache_count;
  }
 return size;
}
void detect_eol()
{long p;
 p=next_break(0);
 if(byte_at(p)==13)
  {eol[0]=13;eol[1]=0;eol_size=1;
   if(byte_at(p+1)==10){eol[1]=10;eol[2]=0;eol_size=2;}}
}
long forward(long pos)
{int c;
 if(pos>=size)return size;
 c=byte_at(pos);
 if(c==13 && byte_at(pos+1)==10)return pos+2;
 if(c>=128 && byte_at(pos+1)>=128)return pos+2;
 return pos+1;
}
long backward(long pos)
{int c;
 if(pos<=0)return 0;
 c=byte_at(pos-1);
 if(c==10 && byte_at(pos-2)==13)return pos-2;
 if(c>=128 && byte_at(pos-2)>=128)return pos-2;
 return pos-1;
}
long newlines(long from,long to)
{long p,n;
 n=0;p=from;
 while(p<to){p=next_break(p);if(p>=to)break;n++;p=forward(p);}
 return n;
}
void move_cursor(long to)
{
 if(to<0)to=0;if(to>size)to=size;
 if(to>cursor)line_number=line_number+newlines(cursor,to);
 else if(to<cursor)line_number=line_number-newlines(to,cursor);
 cursor=to;
}
int add_work(long start,long length,int file)
{
 if(length<=0)return 1;
 if(work_count)
  {if(work[work_count-1].file==file && work[work_count-1].start+work[work_count-1].length==start)
    {work[work_count-1].length=work[work_count-1].length+length;return 1;}}
 if(work_count>=PIECES){note("编辑段已满，请保存后重开");return 0;}
 work[work_count].start=start;work[work_count].length=length;work[work_count].file=file;
 work_count++;return 1;
}
int range_work(long from,long to)
{int k;long p,a,b;
 p=0;
 for(k=0;k<piece_count;k++)
  {a=from;if(a<p)a=p;b=to;if(b>p+pieces[k].length)b=p+pieces[k].length;
   if(a<b){if(add_work(pieces[k].start+a-p,b-a,pieces[k].file)==0)return 0;}
   p=p+pieces[k].length;
  }
 return 1;
}
void snapshot_edit()
{
 memcpy(undo,pieces,piece_count*9);undo_count=piece_count;
 undo_size=size;undo_cursor=cursor;undo_view=view;undo_line=line_number;undo_revision=revision;undo_valid=1;
}
void commit_edit(long from,long remove,long n,long added)
{int k;long old_line;
 old_line=line_number;
 if(from<cursor)old_line=old_line-newlines(from,cursor);
 else if(from>cursor)old_line=old_line+newlines(cursor,from);
 snapshot_edit();
 memcpy(pieces,work,work_count*9);piece_count=work_count;
 for(k=0;k<ROWS;k++)
  {if(render_valid[k]==0)continue;
   if(render_start[k]>from+remove)
    {render_start[k]=render_start[k]-remove+n;render_end[k]=render_end[k]-remove+n;}
   else if(render_end[k]>=from)render_valid[k]=0;}
 size=size-remove+n;cursor=from+n;line_number=old_line+added;
 serial++;revision=serial;
 selecting=0;
}
int replace(long from,long remove,char &text[],int n)
{int written,tail,part;long added;
 if(from<0 || remove<0 || from+remove>size || n<0)return 0;
 work_count=0;
 if(range_work(0,from)==0)return 0;
 if(add_work(add_size,n,1)==0)return 0;part=work_count-1;
 if(range_work(from+remove,size)==0)return 0;
 added=0;
 for(written=0;written<n;written++)
  {if(text[written]==13){added++;if(written+1<n && text[written+1]==10)written++;}
   else if(text[written]==10)added++;}
 if(n)
  {if(n>CACHE){note("一次插入过长");return 0;}
   if(pending_count+n>CACHE){if(flush_add()==0)return 0;}
   memcpy(pending+pending_count,text,n);pending_count=pending_count+n;add_size=add_size+n;
  }
 commit_edit(from,remove,n,added);
 // Preserve the visible document cache when an edit fits inside it.
 if(from>=cache_start && from+remove<=cache_start+cache_count && from-cache_start+n<=CACHE)
  {written=from-cache_start;
   tail=cache_count-written-remove;if(tail>CACHE-written-n)tail=CACHE-written-n;
   memmove(cache+written+n,cache+written+remove,tail);
   memcpy(cache+written,text,n);cache_count=written+n+tail;cache[cache_count]=0;
   hint=0;hint_start=0;}
 else invalidate();
 if(n){edit_piece=part;edit_end=cursor;edit_revision=revision;}else edit_revision=-1;
 return 1;
}
void undo_edit()
{long v;int k;
 if(undo_valid==0){note("没有可撤销的修改");return;}
 selecting=0;memset(render_valid,0,ROWS);
 memcpy(work,pieces,piece_count*9);k=piece_count;
 memcpy(pieces,undo,undo_count*9);piece_count=undo_count;
 memcpy(undo,work,k*9);undo_count=k;
 v=size;size=undo_size;undo_size=v;
 v=cursor;cursor=undo_cursor;undo_cursor=v;
 v=view;view=undo_view;undo_view=v;
 v=line_number;line_number=undo_line;undo_line=v;
 v=revision;revision=undo_revision;undo_revision=v;
 invalidate();
}
int copy_selected()
{if(selection()==0){note("请先选择文本");return 0;}
 work_count=0;if(range_work(sel_from,sel_to)==0)return 0;
 memcpy(clip,work,work_count*9);clip_count=work_count;
 clip_size=sel_to-sel_from;clip_lines=newlines(sel_from,sel_to);selecting=0;note("已复制");return 1;
}
void cut_selected()
{if(copy_selected()){if(replace(sel_from,sel_to-sel_from,"",0))note("已剪切");}}
int paste_text()
{int k;long from,to;
 if(clip_size==0){note("剪贴板为空");return 0;}
 selection();from=sel_from;to=sel_to;
 work_count=0;if(range_work(0,from)==0)return 0;
 for(k=0;k<clip_count;k++)if(add_work(clip[k].start,clip[k].length,clip[k].file)==0)return 0;
 if(range_work(to,size)==0)return 0;
 commit_edit(from,to-from,clip_size,clip_lines);invalidate();note("已粘贴");return 1;
}
int replace_selected(char &text[],int n)
{selection();return replace(sel_from,sel_to-sel_from,text,n);}
int insert_code(long c)
{char text[2];int n;
 text[0]=c;n=1;
 if(c>>8){text[1]=c>>8;n=2;}
 return replace_selected(text,n);
}
void backspace()
{long p;
 if(selection()){replace(sel_from,sel_to-sel_from,"",0);return;}
 if(cursor==0)return;p=backward(cursor);replace(p,cursor-p,"",0);
}
void delete_next()
{
 if(selection()){replace(sel_from,sel_to-sel_from,"",0);return;}
 if(cursor<size)replace(cursor,forward(cursor)-cursor,"",0);
}
void newline()
{long p;int n,c;
 selection();p=sel_from;
 while(p>0){c=byte_at(p-1);if(c==13 || c==10)break;p--;}
 memcpy(input,eol,eol_size);n=eol_size;
 while(p<sel_from && n<100)
  {c=byte_at(p);if(c!=32 && c!=9)break;input[n]=c;n++;p++;}
 replace_selected(input,n);
}
int write_document(char fp)
{int k,n;long p,left;char from;
 if(flush_add()==0)return 0;
 if(header_size)
  {rewind(basefp);if(fread(copybuf,1,header_size,basefp)!=header_size)return 0;
   if(fwrite(copybuf,1,header_size,fp)!=header_size)return 0;}
 for(k=0;k<piece_count;k++)
  {if(pieces[k].file)from=addfp;else from=basefp;
   p=pieces[k].start;left=pieces[k].length;
   if(fseek(from,p,0)<0)return 0;
   while(left>0)
    {n=CACHE;if(left<n)n=left;
     if(fread(copybuf,1,n,from)!=n)return 0;
     if(fwrite(copybuf,1,n,fp)!=n)return 0;
     left=left-n;
    }
  }
 invalidate();return 1;
}
int save_text()
{char fp;int ok;
 if(flush_add()==0)return 0;
 fp=fopen("/LAVA/edit.new","w");if(fp==0){note("写不了保存文件");return 0;}
 ok=write_document(fp);fclose(fp);
 if(ok==0){note("保存失败，源文件未改");return 0;}
 close_text();
 fp=fopen(path,"r");
 if(fp)
  {fclose(fp);
   if(copy_file(path,"/LAVA/edit.bak")==0)
    {reopen_text();note("备份失败，源文件未改");return 0;}
  }
 ok=copy_file("/LAVA/edit.new",path);
 if(reopen_text()==0)return 0;
 if(ok==0){note("写入失败，备份在edit.bak");return 0;}
 DeleteFile("/LAVA/edit.new");saved_revision=revision;note("已保存");return 1;
}

// A visual row wraps without splitting a GB2312 character or a CRLF pair.
void visual_row(long start,int row,int wanted,int draw)
{long p,q;int c,w,col,n,k;
 if(row>=0)
  {if(render_valid[row] && render_start[row]==start && (cursor<start || cursor>render_end[row]))
    {next_row=render_end[row];strcpy(rowtext,screen_rows+row*28);return;}}
 p=start;col=0;n=0;hit_position=start;
 while(p<size && col<COLS)
  {if(p<cache_start || p>=cache_start+cache_count){if(byte_at(p)<0)break;}
   k=COLS-col;if(k>cache_start+cache_count-p)k=cache_start+cache_count-p;
   k=AsciiRun(cache+p-cache_start,k);
   if(k)
    {if(cursor>=p && cursor<p+k){cursor_row=row;cursor_col=col+cursor-p;}
     if(wanted>=col){w=wanted-col;if(w>k)w=k;hit_position=p+w;}
     memcpy(rowtext+n,cache+p-cache_start,k);n=n+k;col=col+k;p=p+k;continue;}
   c=cache[p-cache_start];
   if(p==cursor){cursor_row=row;cursor_col=col;}
   if(c==13 || c==10)break;
   q=p+1;w=1;
   if(c>=128){if(byte_at(q)>=128){q++;w=2;}}
   if(c==9)w=4-(col%4);
   if(col+w>COLS)break;
   if(col+w<=wanted)hit_position=q;
   if(c==9){for(k=0;k<w;k++){rowtext[n]=32;n++;}}
   else
    {if(c<32)c=32;rowtext[n]=c;n++;
     if(q-p==2){rowtext[n]=byte_at(p+1);n++;}}
   col=col+w;p=q;
  }
 if(p==cursor && p==size && cursor_row<0){cursor_row=row;cursor_col=col;}
 if(wanted>=col)hit_position=p;
 if(byte_at(p)==13 || byte_at(p)==10)
  {if(p==cursor){cursor_row=row;cursor_col=col;}p=forward(p);}
 next_row=p;rowtext[n]=0;
 if(row>=0){render_start[row]=start;render_end[row]=p;render_valid[row]=1;}
 if(draw)TextOut(0,12+row*12,rowtext,1);
}
long previous_row(long pos)
{long p,last;
 if(pos<=0)return 0;
 p=backward(pos);
 if(byte_at(p)==13 || byte_at(p)==10)p=backward(p);
 while(p>0){if(byte_at(p-1)==13 || byte_at(p-1)==10)break;p--;}
 last=p;
 while(p<pos)
  {visual_row(p,-1,0,0);if(next_row>=pos || next_row==p)return p;last=p;p=next_row;}
 return last;
}
void layout()
{int row,count;long p;
 count=ROWS;if(input_mode)count=4;
 if(view>size)view=size;
 while(cursor<view)view=previous_row(view);
 for(;;)
  {cursor_row=-1;p=view;
   for(row=0;row<count;row++){rows[row]=p;visual_row(p,row,0,0);strcpy(screen_rows+row*28,rowtext);p=next_row;}
   rows[count]=p;
   if(cursor_row>=0){if(input_mode==0 || cursor_row<4)break;}
   if(rows[1]<=view)break;view=rows[1];
  }
}
int column_at(long start,long to)
{long p;int col,c,n;
 p=start;col=0;
 while(p<to && col<COLS)
  {c=byte_at(p);if(c<0 || c==13 || c==10)break;
   if(c==9){col=col+4-col%4;p++;}
   else if(c>=128){n=forward(p)-p;col=col+n;p=p+n;}
   else
    {n=COLS-col;if(n>to-p)n=to-p;if(n>cache_start+cache_count-p)n=cache_start+cache_count-p;
     n=AsciiRun(cache+p-cache_start,n);if(n==0)n=1;col=col+n;p=p+n;}
  }
 return col;
}
void erase_marks()
{int r;
 for(r=0;r<marked_rows;r++)
  if(marked_right[r]>marked_left[r])Block(marked_left[r]*6,12+r*12,marked_right[r]*6-1,23+r*12,2);
 marked_rows=0;
}
void draw_marks(int count)
{int r,left,right,c;long end;
 if(selection()==0)return;
 marked_rows=count;
 for(r=0;r<count;r++)
  {left=0;right=0;end=rows[r+1];
   if(sel_from<end && sel_to>rows[r])
    {if(sel_from>rows[r])left=column_at(rows[r],sel_from);
     if(sel_to<end)right=column_at(rows[r],sel_to);
     else
      {right=column_at(rows[r],end);c=byte_at(end-1);if(c==13 || c==10)right=COLS;}
     if(right>left)Block(left*6,12+r*12,right*6-1,23+r*12,2);}
   marked_left[r]=left;marked_right[r]=right;
  }
}
void paint()
{int row,x,y,count,k,at,full;long p;
 layout();full=screen_valid==0 || input_mode!=old_input_mode;
 if(full){ClearScreen();marked_rows=0;}
 else erase_marks();
 if(full==0 && old_cursor_row>=0)
  {x=old_cursor_col;if(x>=COLS)x=COLS-1;y=12+old_cursor_row*12;
   Line(x*6,y+11,x*6+5,y+11,0x42);}
 if(message[0])strcpy(title,message);
 else
  {if(selecting)sprintf(title,"M L%d %s",line_number,filename);else sprintf(title,"L%d %s",line_number,filename);
   if(dirty())strcat(title," *");}
 if(full || strcmp(title,old_title))
  {Block(0,0,159,10,0);TextOut(0,0,title,1);strcpy(old_title,title);}
 Line(0,11,159,11,0x41);
 count=ROWS;if(input_mode)count=4;
 for(row=0;row<count;row++)
  {at=row*28;
   if(full || strcmp(screen_rows+at,old_rows+at))
    {k=0;
     if(full==0)
      {while(screen_rows[at+k] && screen_rows[at+k]==old_rows[at+k])k++;
       // A common prefix can end between the two bytes of a GB2312 character.
       x=0;while(x<k){if(old_rows[at+x]>=128)x=x+2;else x++;}
       if(x>k)k--;}
     y=12+row*12;Block(k*6,y,159,y+11,0);
     TextOut(k*6,y,screen_rows+at+k,1);strcpy(old_rows+at,screen_rows+at);}
  }
 draw_marks(count);
 if(cursor_row>=0)
  {x=cursor_col;if(x>=COLS)x=COLS-1;y=12+cursor_row*12;Line(x*6,y+11,x*6+5,y+11,0x42);}
 old_cursor_row=cursor_row;old_cursor_col=cursor_col;old_input_mode=input_mode;screen_valid=1;
 frame_revision=-1;if(message[0]==0 && selecting==0)frame_revision=revision;
 if(input_mode){Refresh();return;}
 if(review_mode)
  {TextOut(0,120,"输入:替换 下页:跳过",1);TextOut(0,132,"跳出:返回",1);Refresh();return;}
 if(full)
  {TextOut(4,120,"输入",1);TextOut(40,120,"<",1);TextOut(72,120,">",1);
   TextOut(100,120,"退格",1);TextOut(132,120,"换行",1);
   TextOut(4,132,"保存",1);TextOut(36,132,"撤销",1);TextOut(68,132,"编译",1);
   TextOut(100,132,"更多",1);TextOut(132,132,"退出",1);
   Line(0,119,159,119,0x41);Line(0,131,159,131,0x41);
   for(x=32;x<160;x=x+32)Line(x,120,x,143,0x41);}
 Refresh();
}
void vertical(int down)
{long to;int wanted;
 layout();if(cursor_row<0)return;wanted=cursor_col;
 if(down)
  {visual_row(rows[cursor_row],-1,0,0);to=next_row;
   if(to>=size){move_cursor(size);return;}}
 else to=previous_row(rows[cursor_row]);
 visual_row(to,-1,wanted,0);move_cursor(hit_position);
}
void page(int down)
{int k;long p;
 p=cursor;
 for(k=0;k<ROWS;k++)
  {if(down){visual_row(p,-1,0,0);if(next_row==p)break;p=next_row;}
   else p=previous_row(p);}
 move_cursor(p);view=p;
}
int field(char &prompt[],char &text[],int most)
{long c;int n,mode,k;
 mode=0;n=strlen(text);screen_valid=0;InputSession(1);
 for(;;)
  {k=0;while(n-k>COLS){if(text[k]>=128 && text[k+1]>=128)k=k+2;else k++;}
   ClearScreen();TextOut(0,0,prompt,1);TextOut(0,24,text+k,1);Refresh();
   c=GetWord(mode);mode=3;
   if(c==27){InputSession(0);return 0;}if(c==13){InputSession(0);return 1;}
   if(c==8 || c==127)
    {if(n>0){n--;if(n>0 && text[n]>=128 && text[n-1]>=128)n--;text[n]=0;}}
   else if(c>=32)
    {if(n+1<most){text[n]=c;n++;if(c>>8){if(n+1<most){text[n]=c>>8;n++;}else n--;}
     text[n]=0;}}
  }
}
void jump_line(long target)
{long p,n;
 if(target<1)target=1;p=0;n=1;
 while(p<size && n<target)
  {p=next_break(p);if(p>=size)break;n++;p=forward(p);}
 cursor=p;line_number=n;view=p;
}
void go_line()
{long target;int k;
 input[0]=0;if(field("跳到行: 输入确认",input,12)==0)return;
 target=0;for(k=0;input[k];k++){if(input[k]<'0' || input[k]>'9'){note("请输入行号");return;}target=target*10+input[k]-'0';}
 jump_line(target);
}
void line_home()
{long p;int c;
 p=cursor;while(p>0){c=byte_at(p-1);if(c==13 || c==10)break;p--;}
 move_cursor(p);
}
void line_end() {move_cursor(next_break(cursor));}
long boundary_after(long p,long to)
{int n;
 while(p<to)
  {if(byte_at(p)<0)return size;
   n=to-p;if(n>cache_start+cache_count-p)n=cache_start+cache_count-p;
   n=AsciiRun(cache+p-cache_start,n);
   if(n)p=p+n;else p=forward(p);
  }
 return p;
}
long find_from(long start,long stop)
{long p,q,at,end,to;int n;
 n=strlen(pattern);if(n==0)return -1;p=start;
 while(p<stop)
  {if(byte_at(p)<0)return -1;
   q=strstr(cache+p-cache_start,pattern);
   if(q)
    {at=cache_start+q-cache;if(at>=stop)return -1;
     if(pattern[0]>=128 || pattern[0]==10)
      {to=boundary_after(p,at);if(to!=at){p=to;continue;}}
     return at;
    }
   end=cache_start+cache_count;if(end>=size)return -1;
   to=end-n+1;if(to>p)p=boundary_after(p,to);
   invalidate();
  }
 return -1;
}
int find_next(int include)
{long start,p;
 if(pattern[0]==0){note("请先输入查找文本");return 0;}
 start=cursor;if(include==0){if(selection())start=sel_to;else start=forward(cursor);}
 p=find_from(start,size);if(p<0)p=find_from(0,start);
 if(p<0){note("未找到");return 0;}
 move_cursor(p);anchor=p;selecting=1;move_cursor(p+strlen(pattern));view=p;return 1;
}
void find_text()
{
 if(field("查找: 输入确认",pattern,64)==0)return;
 if(pattern[0])find_next(1);
}
int stream_write(char fp,char &text[],int n)
{int at,k;
 at=0;
 while(at<n)
  {k=CACHE-stream_count;if(k>n-at)k=n-at;
   memcpy(copybuf+stream_count,text+at,k);stream_count=stream_count+k;at=at+k;
   if(stream_count==CACHE)
    {if(fwrite(copybuf,1,CACHE,fp)!=CACHE)return 0;stream_count=0;}}
 return 1;
}
int write_range(char fp,long from,long to)
{long p;int n;
 p=from;
 while(p<to)
  {if(byte_at(p)<0)return 0;
   n=cache_start+cache_count-p;if(n>to-p)n=to-p;
   if(stream_write(fp,cache+p-cache_start,n)==0)return 0;p=p+n;}
 return 1;
}
long replace_all()
{char fp;int n,w,ok;long pos,at,count,start,length;
 if(pattern[0]==0)return 0;
 at=find_from(0,size);if(at<0){note("未找到");return 0;}
 fp=fopen("/LAVA/edit.replace","w");if(fp==0){note("写不了替换文件");return -1;}
 screen_valid=0;count=0;pos=0;ok=1;stream_count=0;
 while(at>=0)
  {if(write_range(fp,pos,at)==0){ok=0;break;}
   n=strlen(replacement);if(stream_write(fp,replacement,n)==0){ok=0;break;}
   count++;pos=at+strlen(pattern);
   if(count%16==0)
    {sprintf(title,"已替换 %d 跳出:取消",count);ClearScreen();TextOut(0,0,title,1);Refresh();
     if(Inkey()==27){ok=0;break;}}
   at=find_from(pos,size);
  }
 if(ok)ok=write_range(fp,pos,size);
 if(ok && stream_count){if(fwrite(copybuf,1,stream_count,fp)!=stream_count)ok=0;}
 fclose(fp);
 if(ok==0){DeleteFile("/LAVA/edit.replace");note("替换未完成，源文件未改");return -1;}
 if(flush_add()==0){DeleteFile("/LAVA/edit.replace");return -1;}
 fp=fopen("/LAVA/edit.replace","r");if(fp==0){note("读不了替换文件");return -1;}
 start=add_size;length=0;
 if(fseek(addfp,disk_size,0)<0)ok=0;
 while(ok)
  {n=fread(copybuf,1,CACHE,fp);if(n<=0){if(feof(fp)==0)ok=0;break;}
   w=fwrite(copybuf,1,n,addfp);add_size=add_size+w;disk_size=add_size;length=length+w;
   if(w!=n){ok=0;break;}}
 fclose(fp);DeleteFile("/LAVA/edit.replace");
 if(ok==0){note("替换写入失败，源文件未改");return -1;}
 work_count=0;add_work(start,length,1);commit_edit(0,size,length,0);
 cursor=0;view=0;line_number=1;invalidate();sprintf(message,"已替换 %d 处",count);return count;
}
void replace_text()
{int key;
 if(field("查找: 输入确认",pattern,64)==0 || pattern[0]==0)return;
 replacement[0]=0;if(field("替换为: 输入确认",replacement,64)==0)return;
 ClearScreen();TextOut(0,0,"输入:逐个替换",1);TextOut(0,24,"下页:全部替换",1);
 TextOut(0,48,"跳出:取消",1);Refresh();key=getchar();
 if(key==14){replace_all();return;}if(key!=13)return;
 if(find_next(1)==0)return;
 review_mode=1;screen_valid=0;
 for(;;)
  {paint();key=getchar();message[0]=0;
   if(key==27)break;
   if(key==13)
    {if(replace_selected(replacement,strlen(replacement))==0)break;
     // Continue after the inserted bytes; do not search them again in this review.
     if(find_from(cursor,size)<0)break;
     find_next(1);}
   else if(key==14){if(find_from(cursor,size)<0)break;find_next(1);}
  }
 review_mode=0;screen_valid=0;
}
// Continue an append range and redraw one unwrapped row. Other edits use the general path.
int fast_insert(long code)
{char text[2];int n,row,col,at,length,k,tail,offset,y;
 if(input_mode!=1 || old_input_mode!=1 || screen_valid==0 || selecting || marked_rows)return 0;
 if(frame_revision!=revision || edit_revision!=revision || edit_end!=cursor || revision==saved_revision)return 0;
 if(edit_piece<0 || edit_piece>=piece_count || cursor_row<0 || cursor_row>=4)return 0;
 text[0]=code;n=1;
 if(code>>8){text[1]=code>>8;n=2;if(text[0]<128 || text[1]<128)return 0;}
 else if(text[0]<32 || text[0]>=128)return 0;
 row=cursor_row;col=cursor_col;at=row*28;length=strlen(screen_rows+at);
 if(length+n>=COLS || cursor!=rows[row]+col || pending_count+n>CACHE)return 0;
 if(cursor<cache_start || rows[row]+length>cache_start+cache_count || cursor-cache_start+n>CACHE)return 0;
 if(AsciiRun(cache+cursor-cache_start,length-col)!=length-col)return 0;
 if(pieces[edit_piece].file!=1 || pieces[edit_piece].start+pieces[edit_piece].length!=add_size)return 0;
 snapshot_edit();
 memcpy(pending+pending_count,text,n);pending_count=pending_count+n;add_size=add_size+n;
 pieces[edit_piece].length=pieces[edit_piece].length+n;
 offset=cursor-cache_start;tail=cache_count-offset;if(tail>CACHE-offset-n)tail=CACHE-offset-n;
 memmove(cache+offset+n,cache+offset,tail);memcpy(cache+offset,text,n);
 cache_count=offset+n+tail;cache[cache_count]=0;hint=0;hint_start=0;
 size=size+n;cursor=cursor+n;serial++;revision=serial;edit_revision=revision;edit_end=cursor;
 render_end[row]=render_end[row]+n;
 for(k=row+1;k<4;k++)
  {rows[k]=rows[k]+n;render_start[k]=render_start[k]+n;render_end[k]=render_end[k]+n;}
 rows[4]=rows[4]+n;memset(render_valid+4,0,ROWS-4);
 memmove(screen_rows+at+col+n,screen_rows+at+col,length-col+1);
 memcpy(screen_rows+at+col,text,n);strcpy(old_rows+at,screen_rows+at);
 y=12+row*12;Block(col*6,y,159,y+11,0);TextOut(col*6,y,screen_rows+at+col,1);
 cursor_col=col+n;old_cursor_col=cursor_col;
 Line(cursor_col*6,y+11,cursor_col*6+5,y+11,0x42);Refresh();frame_revision=revision;return 1;
}
void type_code(long code)
{message[0]=0;if(fast_insert(code)==0){insert_code(code);paint();}}
void typing()
{long c;int mode;
 input_mode=1;mode=0;InputSession(1);paint();
 for(;;)
  {c=GetWord(mode);mode=3;message[0]=0;
   if(c==27)break;
   if(c==13)newline();else if(c==8)backspace();else if(c==127)delete_next();
   else if(c==20)vertical(0);else if(c==21)vertical(1);
   else if(c==22)move_cursor(forward(cursor));else if(c==23)move_cursor(backward(cursor));
   else if(c==9 || c>=32){type_code(c);continue;}
   paint();
  }
 InputSession(0);input_mode=0;
}
int ask_close()
{int c;
 if(dirty()==0)return 1;
 screen_valid=0;ClearScreen();TextOut(0,0,"源文件有修改",1);TextOut(0,24,"输入:保存  下页:放弃",1);
 TextOut(0,48,"跳出:继续编辑",1);Refresh();c=getchar();
 if(c==13)return save_text();if(c==14)return 1;return 0;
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
int read_path(char fp,char &to[],int most);
void compile_text()
{char fp;int r,c;long target;char out[24];
 screen_valid=0;selecting=0;
 if(dirty()){if(save_text()==0)return;}
 // Also save a new, empty document whose path does not exist yet.
 fp=fopen(path,"r");if(fp)fclose(fp);else if(save_text()==0)return;
 fp=fopen("/LAVA/lavac.job","w");if(fp==0){note("写不了编译任务");return;}
 lav_out(path,out);
 fwrite(path,1,strlen(path),fp);fwrite("\n",1,1,fp);fwrite(out,1,strlen(out),fp);fwrite("\n",1,1,fp);fclose(fp);
 DeleteFile("/LAVA/edit.err");close_text();r=Exec("/LAVA/lavac.lav",0,0);
 DeleteFile("/LAVA/lavac.job");
 if(reopen_text()==0)return;
 if(r!=0)
  {note("编译失败或未安装lavac.lav");fp=fopen("/LAVA/edit.err","r");
   if(fp)
    {if(read_path(fp,input,PATH_SIZE) && strcmp(input,path)==0)
      {target=0;c=getc(fp);while(c>='0' && c<='9'){target=target*10+c-'0';c=getc(fp);}
       jump_line(target);sprintf(message,"编译错误: 第%d行",line_number);}
     fclose(fp);}
   return;
  }
 ClearScreen();TextOut(0,0,"编译完成。输入:运行",1);TextOut(0,24,"跳出:返回编辑",1);
 TextOut(0,48,out+6,1);Refresh();
 if(getchar()==13)
  {close_text();r=Exec(out,0,0);reopen_text();sprintf(message,"程序退出码: %d",r);}
 else note("编译完成");
}
void save_as()
{char fp;int k,last;
 strcpy(input,path);if(field("另存为: 输入完整路径",input,PATH_SIZE)==0)return;
 if(input[0]!=47){note("请输入完整路径");return;}
 last=0;for(k=0;input[k];k++){title[k]=tolower(input[k]);if(input[k]==47)last=k+1;}title[k]=0;
 if(k==last || k-last>16){note("文件名需为1至16字节");return;}
 if(strcmp(input+last,".")==0 || strcmp(input+last,"..")==0 || strchr(input,92)){note("文件名无效");return;}
 if(strstr(title,"/lava/edit.")==title){note("此名称用于编辑临时文件");return;}
 if(strcmp(input,path)==0){save_text();return;}
 fp=fopen(input,"r");
 if(fp)
  {fclose(fp);screen_valid=0;ClearScreen();TextOut(0,0,"文件已存在，输入:覆盖",1);
   TextOut(0,24,"跳出:取消",1);Refresh();if(getchar()!=13)return;}
 strcpy(browse,path);strcpy(path,input);
 if(save_text()==0)strcpy(path,browse);
 last=0;for(k=0;path[k];k++)if(path[k]==47)last=k+1;
 strcpy(filename,path+last);
}
void command_name(int n)
{
 if(n==0)strcpy(title,"标记/取消");else if(n==1)strcpy(title,"全选");
 else if(n==2)strcpy(title,"复制");else if(n==3)strcpy(title,"剪切");
 else if(n==4)strcpy(title,"粘贴");else if(n==5)strcpy(title,"查找");
 else if(n==6)strcpy(title,"下一个");else if(n==7)strcpy(title,"替换");
 else if(n==8)strcpy(title,"行首");else if(n==9)strcpy(title,"行尾");
 else if(n==10)strcpy(title,"跳到行");else strcpy(title,"另存为");
}
int more_menu()
{int n,key,x,y,chosen;
 chosen=0;screen_valid=0;marked_rows=0;
 for(;;)
  {ClearScreen();TextOut(0,0,"编辑命令 跳出:返回",1);
   for(n=0;n<12;n++)
    {command_name(n);x=(n%2)*80;y=12+(n/2)*20;
     TextOut(x+4,y+4,title,1);Rectangle(x,y,x+79,y+19,1);
     if(n==chosen)Block(x+1,y+1,x+78,y+18,2);}
   Refresh();key=getchar();
   if(key==27)return -1;if(key==13)return chosen;
   if(key==20)chosen--;else if(key==21)chosen++;
   else if(key==23)chosen--;else if(key==22)chosen++;
   else if(key==1)
    {x=PenX();y=PenY();while(CheckKey(1))Delay(10);
     if(y>=12 && y<132)return (y-12)/20*2+x/80;}
   if(chosen<0)chosen=0;if(chosen>11)chosen=11;
  }
}
void more()
{int n;
 n=more_menu();
 if(n==0)mark_text();else if(n==1)select_all();else if(n==2)copy_selected();
 else if(n==3)cut_selected();else if(n==4)paste_text();else if(n==5)find_text();
 else if(n==6)find_next(0);else if(n==7)replace_text();else if(n==8)line_home();
 else if(n==9)line_end();else if(n==10)go_line();else if(n==11)save_as();
}
long touch_position(int x,int y)
{int row;
 if(x<0)x=0;if(x>159)x=159;row=(y-12)/12;if(row<0)row=0;if(row>=ROWS)row=ROWS-1;
 visual_row(rows[row],-1,x/6,0);return hit_position;
}
void touch_text(int x,int y)
{long start,to;int xx,yy;
 start=touch_position(x,y);move_cursor(start);
 while(CheckKey(1))
  {xx=PenX();yy=PenY();
   if(yy>=12 && yy<120)
    {to=touch_position(xx,yy);
     if(to!=cursor)
      {if(selecting==0){anchor=start;selecting=1;}move_cursor(to);paint();}}
   Delay(10);
  }
}
void edit()
{int key,x,y,action;long c;
 for(;;)
  {paint();key=getchar();message[0]=0;
   if(key==1)
    {x=PenX();y=PenY();
     if(y>=12 && y<120){touch_text(x,y);continue;}
     while(CheckKey(1))Delay(10);
     if(y<12){go_line();continue;}
     if(y>=144)continue;
     action=x/32;if(y>=132)action=action+5;
     if(action==0)typing();else if(action==1)move_cursor(backward(cursor));
     else if(action==2)move_cursor(forward(cursor));else if(action==3)backspace();
     else if(action==4)newline();else if(action==5)save_text();else if(action==6)undo_edit();
     else if(action==7)compile_text();else if(action==8)more();else if(action==9){if(ask_close())return;}
    }
   else if(key==13)typing();else if(key==27){if(selecting)selecting=0;else if(ask_close())return;}
   else if(key==20)vertical(0);else if(key==21)vertical(1);
   else if(key==22)move_cursor(forward(cursor));else if(key==23)move_cursor(backward(cursor));
   else if(key==19)page(0);else if(key==14)page(1);
   else if(key==8)backspace();else if(key==127)delete_next();
  }
}
int read_path(char fp,char &to[],int most)
{int n,c;
 n=0;for(;;){c=getc(fp);if(c<0 || c==10 || c==13)break;if(n>=most-1)return 0;to[n]=c;n++;}
 to[n]=0;return n>0;
}
// A file chosen: edit it, or delete it (asked again first). Whether to edit it.
int file_action()
{int key;
 ClearScreen();TextOut(0,0,filename,1);TextOut(0,24,"输入:编辑  下页:删除",1);
 TextOut(0,48,"跳出:返回",1);Refresh();
 key=getchar();
 if(key==13)return 1;
 if(key==14)
  {ClearScreen();TextOut(0,0,"删除这个文件?",1);TextOut(0,24,filename,1);
   TextOut(0,48,"输入:删除  跳出:取消",1);Refresh();
   if(getchar()==13 && DeleteFile(path)==0)
    {ClearScreen();TextOut(0,0,"删不了这个文件",1);Refresh();getchar();}
  }
 return 0;
}
int choose_source()
{int k,last;
 strcpy(browse,"/LavaData/");if(ChDir(browse)==0){MakeDir("/LavaData");ChDir(browse);}
 SetList(1,128);                        // the list opens where it was left, from the top at first
 for(;;)
  {ChDir(browse);
   if(FileList(filename)==0)
    {ClearScreen();TextOut(0,0,"输入:新建  跳出:退出",1);Refresh();if(getchar()!=13)return 0;
     filename[0]=0;if(field("新文件名 (最多16字节)",filename,17)==0)continue;
     if(filename[0]==0)strcpy(filename,"new.c");
     if(strchr(filename,'/') || strchr(filename,92) || strcmp(filename,".")==0 || strcmp(filename,"..")==0)continue;
     if(strlen(browse)+strlen(filename)>=PATH_SIZE){note("路径太长");continue;}
     strcpy(path,browse);strcat(path,filename);return 2;
    }
   if(ChDir(filename))
    {if(strcmp(filename,"..")==0)
      {last=-1;for(k=0;browse[k+1];k++)if(browse[k]==47)last=k;if(last>=0)browse[last+1]=0;}
     else if(strlen(browse)+strlen(filename)+2<PATH_SIZE){strcat(browse,filename);strcat(browse,"/");}
     SetList(1,128);                    // another folder: from its top
     continue;
    }
   if(strlen(browse)+strlen(filename)>=PATH_SIZE){note("路径太长");continue;}
   strcpy(path,browse);strcat(path,filename);
   if(file_action())return 1;
  }
}
void main()
{char fp;int selected,k,last;
 WholeScreen(1);SetScreen(1);
 fp=fopen("/LAVA/edit.job","r");selected=0;
 if(fp){selected=read_path(fp,path,PATH_SIZE);fclose(fp);DeleteFile("/LAVA/edit.job");}
 if(selected==0)selected=choose_source();
 if(selected==0)return;
 last=0;for(k=0;path[k];k++)if(path[k]==47)last=k+1;
 if(k-last>16){printf("文件名超过16字节");getchar();return;}strcpy(filename,path+last);
 if(open_text(selected==2)==0){printf("%s\n",message);getchar();close_text();exit(1);}
 detect_eol();edit();close_text();
}
