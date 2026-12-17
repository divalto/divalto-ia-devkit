/* <ifBeginTransaction>1<ifCreateFunction>0<ifCreateFile>0<ifCreateEraseProc>0<ifAlterTable>0<ifCreateIndex>0<ifDropEraseProc>0<ifDropFile>0<ifMoveTable>0<ifGarnissage>0 */
GO
/* <ifAlterTable>1<ifTableName>ART<ifAlterTableDropColumn>0<ifCreateIndex>0<ifDropIndex>0 */
ALTER TABLE [dbo].[ART] ADD [TESTRAJOUT] numeric(1,0) default 0 NOT NULL
GO
/* <ifCreateFile>1<ifCreateTable>1<ifTableName>ART_oldcolumns<ifCreateIndex>0 */
CREATE TABLE [dbo].[ART_oldcolumns] ([ART_ID] int NOT NULL, [MIMARQUE] char(20) NOT NULL, [MIMISESERVICEDT] date NULL, [MIMODELE] char(25) NOT NULL)
GO
INSERT INTO [dbo].[ART_oldcolumns] SELECT [ART_ID],[MIMARQUE],[MIMISESERVICEDT],[MIMODELE] FROM [dbo].[ART]
GO
/* <ifAlterTable>1<ifTableName>ART<ifAlterTableDropColumn>1<champ>MIMARQUE,3,20,0;MIMISESERVICEDT,8,8,0;MIMODELE,3,25,0; */
ALTER TABLE [dbo].[ART] DROP COLUMN [MIMARQUE],[MIMISESERVICEDT],[MIMODELE]
GO
/* <ifDropIndex>1<ifTableName>ART<ifIndexName>MI_ARTMODELE */
DROP INDEX [MI_ARTMODELE] ON [dbo].[ART]
GO
/* <ifCreateIndex>1<ifTableName>ART<ifIndexName>INDEX_A */
CREATE NONCLUSTERED INDEX [INDEX_A] ON [dbo].[ART] ([DOS],[REF],[ARTIND],[ART_ID])
GO
/* <ifCommitTransaction>1<ifCreateFunction>0<ifCreateFile>0<ifCreateEraseProc>0<ifAlterTable>0<ifCreateIndex>0<ifDropEraseProc>0<ifDropFile>0<ifMoveTable>0<ifGarnissage>0 */
GO
