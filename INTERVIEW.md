# Interview walkthrough
## 30-second version
“I used U.S. flight records to compare two reliability metrics. About 20% of completed flights arrived late. If you also count cancellations and diversions, roughly 22% of reported flights were disrupted. I then checked whether ten busy airports still ranked the same under one common departure schedule. Charlotte moved from seventh to fifth-lowest in March. That tells us schedule mix matters to the comparison, not that the schedule caused the disruption.”

Use this wording after you rerun and understand the notebook. Be clear that an AI assistant built the initial analysis and say exactly what you independently checked.

## Five-minute exercise (ไทย)
1. เปิด notebook แล้วหา 6 แถวของ CLT เดือนมีนาคมในตารางท้าย
2. ลองบวกจำนวนเที่ยวที่มีปัญหาแล้วหารด้วยยอดเที่ยวที่รู้ผล จะได้ประมาณ 24.87% นี่คือน้ำหนักตามจำนวนเที่ยวจริงของ CLT
3. ใช้อัตราของ CLT ในแต่ละกลุ่มเหมือนเดิม แต่คูณด้วยน้ำหนักจากตารางบินรวม ม.ค.–ก.พ. แล้วบวกกัน จะได้ประมาณ 23.35% สิ่งที่เปลี่ยนคือน้ำหนัก ไม่ใช่ผลของแต่ละเที่ยว
4. ลองตอบว่า “ถ้าสนามบินไม่มีเที่ยวในหนึ่งกลุ่ม จะทำยังไง?” งานนี้ไม่เดาค่ากลุ่มที่หายและไม่จัดอันดับแบบปรับแล้วให้สนามบินนั้น เพราะเทียบด้วยน้ำหนักชุดเดิมไม่ได้ครบ
5. ลองตอบว่า “แล้วสนามบินไหนดีกว่ากันจริง ๆ?” เราแค่เทียบสถิติภายใต้ตารางเดียวกัน ยังไม่ได้คุมสายการบิน เส้นทาง หรืออากาศ
