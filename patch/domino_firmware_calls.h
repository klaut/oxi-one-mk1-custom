#ifndef DOMINO_FIRMWARE_CALLS_H
#define DOMINO_FIRMWARE_CALLS_H

/* Link-time Thumb symbols for the pinned MkI routines. The cast at each call
 * supplies that routine's audited ABI. Direct BL relocations avoid copying
 * an absolute-address literal into every caller's small code region. */
extern void firmware_0x0800F489(void);
extern void firmware_0x08018FB9(void);
extern void firmware_0x08019529(void);
extern void firmware_0x08022565(void);
extern void firmware_0x0802259D(void);
extern void firmware_0x08028FF9(void);
extern void firmware_0x0802907D(void);
extern void firmware_0x08029201(void);
extern void firmware_0x080314B1(void);
extern void firmware_0x08036661(void);
extern void firmware_0x08036709(void);
extern void firmware_0x08036B99(void);
extern void firmware_0x08037501(void);
extern void firmware_0x08038B91(void);
extern void firmware_0x08039C85(void);
extern void firmware_0x0803EC45(void);
extern void firmware_0x0803EF11(void);
extern void firmware_0x0803F001(void);
extern void firmware_0x0803F701(void);
extern void firmware_0x0803F745(void);
extern void firmware_0x0803F7B9(void);
extern void firmware_0x08041531(void);
extern void firmware_0x08041575(void);
extern void firmware_0x080433ED(void);
extern void firmware_0x08043905(void);
extern void firmware_0x08047979(void);
extern void firmware_0x08047B91(void);
extern void firmware_0x08047F15(void);
extern void firmware_0x08047F5D(void);
extern void firmware_0x080554C5(void);
extern void firmware_0x080554ED(void);
extern void firmware_0x08055981(void);
extern void firmware_0x08055A6D(void);
extern void firmware_0x08055AA1(void);
extern void firmware_0x08063065(void);
extern void firmware_0x080630B5(void);
extern void firmware_0x08063145(void);
extern void firmware_0x0806320B(void);
extern void firmware_0x0806323F(void);

/* Resume labels used by branch-only Thumb adapters. */
extern void firmware_0x0803B749(void);
extern void firmware_0x08031381(void);
extern void firmware_0x080317A5(void);
extern void firmware_0x08031939(void);
extern void firmware_0x080319C3(void);
extern void firmware_0x08031A95(void);
extern void firmware_0x080340AD(void);
extern void firmware_0x080343A1(void);
extern void firmware_0x08035185(void);
extern void firmware_0x0803522F(void);
extern void firmware_0x08035345(void);
extern void firmware_0x0803554B(void);
extern void firmware_0x08035855(void);
extern void firmware_0x08035B33(void);
extern void firmware_0x08035B9D(void);
extern void firmware_0x08035CCD(void);
extern void firmware_0x08035F51(void);
extern void firmware_0x08038EE9(void);
extern void firmware_0x0803B5E5(void);
extern void firmware_0x0803B71B(void);
extern void firmware_0x08049817(void);
extern void firmware_0x08049DB3(void);
extern void firmware_0x0804F357(void);

#define FN(address, type) ((type)firmware_##address)
/* Existing native internal-clock counter reset and interrupt enable. */
extern void firmware_0x0802A0C1(void);
#endif
