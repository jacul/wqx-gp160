# 神州 (FantasyDR's RPG) for the GP160, built from its source "Magic.txt" and the
# data that comes with 神州 (GAMES.md). The source and the data are the authors', so they are not
# kept here: this reads them from SRCDIR, makes three changes, and writes into OUTDIR the
# changed source (shenzhou.txt, GB2312), the program (神州.lav) and packages the GP160's apps
# install (the program into LAVA, its two data files into LavaData).
# Usage: python3 -I shenzhou.py SRCDIR OUTDIR
#   SRCDIR: a folder that holds Magic.txt, and 神州's data files in a folder 神州.
#
# The changes:
# 1. The data's offsets. Magic.txt is the demo v0.993 (2004); the data is 神州's (2007), whose
#    file has 465 more bytes before the tiles and its picture tables elsewhere. Unchanged, the game
#    reads 255×255 "pictures" from erased flash into a 1600-byte buffer.
# 2. The tiles. The game keeps all 256 map tiles (8 KiB) in memory, and the GP160 gives a
#    program 17.7 KiB: with the frames of its map drawing (2.3 KiB at once) it needs about 20.
#    Here the tiles stay in the data file, the last 32 read kept in 1 KiB; globals end at $424D
#    instead of $5E0D. (神州's own build stops at the map with 程序内存不够.)
# 3. Saving. Save wrote a slot into the save file in place (rb+), which the GP160's system can't
#    do; it said 存档保存成功 all the same. Here both slots are written to a new file that then
#    replaces the old one, and a failure says 存档创建失败.
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), 'tools'))
import lavac

SOURCE = 'Magic.txt'
DATA = '神州'

SHIFTED = ['oBlock', 'oMonPic', 'oMonDat', 'oEquPic', 'oItemA', 'oItemB', 'oItemC', 'oItemD', 'oEquPerFix',
           'oEquName', 'oInstead', 'oTitle', 'oMagicDat', 'oMoveMask', 'oItemPic']
MOVED = {'oPicLink': 126407, 'oPicSource': 130503, 'oTitleCG': 176068}

TILE = '''//A tile's 32 bytes, read from the file when not among the last 32 (GP160)
long tile(int b)
{
 int k;
 long pos;
 k=b&31;
 if(ttag[k]!=b)
 {
  pos=ftell(fp);
  fseek(fp,oBlock+b*pLen,0);
  fread(tcache+k*pLen,1,pLen,fp);
  fseek(fp,pos,0);
  ttag[k]=b;
 }
 return tcache+k*pLen;
}
'''

SAVE = '''long Save(int n)
{//The GP160 can't write into a file in place: both slots go to a new file, which then
 //replaces the old one, 64 bytes at a time.
 char savefile,tmp,part[64];
 int k,i,got,bad,len;
 if(n>1)n=1;
 if(n<0)n=0;
 bad=0;
 savefile=fopen("/LavaData/Magic_Save.dat","rb");
 tmp=fopen("/LavaData/Magic_Save.tmp","wb");
 if(tmp==0) bad=1;
 for(k=0;k<2;k++)
 {
  if(bad) break;
  if(k==n)
  {
   if(fwrite(mem,1,MEM_LEN,tmp)!=MEM_LEN) bad=1;
   continue;
  }
  if(savefile) fseek(savefile,k*MEM_LEN,0);
  for(i=0;i<MEM_LEN;i=i+64)
  {
   len=MEM_LEN-i;
   if(len>64) len=64;
   got=0;
   if(savefile) got=fread(part,1,len,savefile);
   if(got<0) got=0;
   memset(part+got,0,len-got);
   if(fwrite(part,1,len,tmp)!=len) bad=1;
  }
 }
 if(savefile) fclose(savefile);
 if(tmp) fclose(tmp);
 if(bad==0)
 {
  tmp=fopen("/LavaData/Magic_Save.tmp","rb");
  savefile=fopen("/LavaData/Magic_Save.dat","wb");
  if(tmp==0||savefile==0) bad=1;
  for(i=0;i<2*MEM_LEN;i=i+64)
  {
   if(bad) break;
   len=2*MEM_LEN-i;
   if(len>64) len=64;
   got=fread(part,1,len,tmp);
   if(got!=len||fwrite(part,1,len,savefile)!=len) bad=1;
  }
  if(tmp) fclose(tmp);
  if(savefile) fclose(savefile);
  if(bad==0) DeleteFile("/LavaData/Magic_Save.tmp");
 }
 if(bad==0)
 {
  MsgPaint(7,5,"存档保存成功",0x48);
  KeyPause(100);
  return True;
 }else
 {
  MsgPaint(7,5,"存档创建失败",0xC8);
  KeyPause(100);
  return False;
 }
}
'''


def replace_once(text, old, new, what):
    if text.count(old) != 1:
        sys.exit(f'{what}: the source is not the one expected')
    return text.replace(old, new)


def port(source):
    """The source's text (str) changed for the GP160."""
    s = source.replace('\r\n', '\n')
    for name in SHIFTED:
        s, n = re.subn(rf'(#define {name} )(\d+)', lambda m: m.group(1) + str(int(m.group(2)) + 465), s)
        if n != 1:
            sys.exit(f'{name}: the source is not the one expected')
    for name, value in MOVED.items():
        s, n = re.subn(rf'(#define {name} )(\d+)', lambda m: m.group(1) + str(value), s)
        if n != 1:
            sys.exit(f'{name}: the source is not the one expected')
    s = replace_once(s, 'char block[8192];', 'char tcache[1024];    //GP160: the last 32 tiles read\nint ttag[32];         //which tile each holds\n//', 'tiles')
    s = replace_once(s, '\tfseek(fp,oBlock,0);\n\tfread(block,1,8192,fp);', '\tmemset(ttag,255,64);', 'loading the tiles')
    s, n = re.subn(r'block\+([^,)]+?)\*pLen', r'tile(\1)', s)
    if n != 6 or 'block+' in s:
        sys.exit('the tiles\' uses: the source is not the one expected')
    s = replace_once(s, '//计算地址函数', TILE + '//计算地址函数', 'where tile goes')
    start = s.index('long Save(int n)')
    end = s.index('//根据号码画Block', start)
    return s[:start] + SAVE + s[end:]


def main():
    args = sys.argv[1:]
    if len(args) != 2:
        sys.exit('usage: shenzhou.py SRCDIR OUTDIR')
    src, out = args[0], args[1]
    os.makedirs(out, exist_ok=True)
    text = port(open(os.path.join(src, SOURCE), 'rb').read().decode('gb18030'))
    source = text.replace('\n', '\r\n').encode('gb18030')
    open(os.path.join(out, 'shenzhou.txt'), 'wb').write(source)
    code = lavac.compile_source(source, 'gp160')
    open(os.path.join(out, '神州.lav'), 'wb').write(code)
    print(f'神州.lav: {len(code)} bytes')
    import lava_port as L
    import nc1020_port as P
    key = P.ggv_tables()
    files = [('LAVA', '神州.lav', code)] + [
        ('LavaData', n, open(os.path.join(src, DATA, n), 'rb').read()) for n in ('GameSource.dat', 'Magic_Save.dat')]
    for folder, name, data in files:
        package = os.path.join(out, os.path.splitext(name)[0] + '.bin')
        open(package, 'wb').write(L.pack(key, folder, name, L.LAVA_TYPE, data))
        print(f'{os.path.basename(package)}: {name} for the folder {folder}')


if __name__ == '__main__':
    main()
