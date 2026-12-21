/* Custom25. Keep the Custom24 note columns and display the range even on
 * an empty second page. No edit, assignment or playback code lives here. */
typedef unsigned char u8;
typedef unsigned u32;
extern int format(char *,u32,const char *,...);
extern void vp_title(void);
extern void commit(void);
extern const u8 *active_work(u8 *);

void voice_pages_title(void) {
    u8 *s=*(u8 **)0x2000a150;
    if (!s || (s[1]!=1 && s[1]!=2) || *(volatile u8 *)0x20000030!=3) {
        vp_title();  /* Domino and Use SORT retain their original headers. */
        return;
    }
    const u8 *editor=*(u8 **)(s+8)+1156;
    unsigned page=editor[0];
    char *title=*(char **)0x2000006c;
    /* Same waiting-note indication as vp_title, with the page still visible. */
    const u8 *w=active_work(s);
    if (w) for (unsigned i=0;i<w[4];i++) {
        const u8 *key=w+8+i*8;
        if (key[5]==8 && key[4]) {
            format(title,24,"Voices %u/2 V%u busy",page,key[4]);
            commit();
            return;
        }
    }
    /* The original renderer supplies the note and CV/Gate detail after
     * turning a knob. ve_activity resets selected to 255 on every page tap. */
    if (editor[3]==255) {
        unsigned first=page==1?1:5, last=page==1?4:(s[1]==1?7:8);
        format(title,24,"Voices %u/2 Notes %u-%u",page,first,last);
    }
    commit();
}
