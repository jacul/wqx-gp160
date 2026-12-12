// yan's compile directives as his help (its page on preprocessor commands) describes them, his examples
// where it gives them: #skip leaves bytes out, #begin puts the variables after it at an address
// until #end, #loaddata gives globals and addresses their first values (load() a file's bytes).
// check_directives.py reads the memory.
int a;
#skip 0x10
char b[2];
#begin 0x3000
char x[4];
long y;
#end
char c[3];
char pic[8];
int s[5];
char r[3][10];
#begin 0x3400
int pb, pc, pp, ps, pr;
#end
#loaddata a=-3;
#loaddata x={1,2,3,4};
#loaddata y=100000;
#loaddata c="Hi";
#loaddata 0x3100={1,2,3,6};
#loaddata 0x3110=7;
#loaddata s={-1,2000,30,50,6000};
#loaddata r={"TC800","NC3000","PC2000"};
#loaddata pic=load("d.dat",2,4);
void main()
{pb=b;pc=c;pp=pic;ps=s;pr=r;
}
