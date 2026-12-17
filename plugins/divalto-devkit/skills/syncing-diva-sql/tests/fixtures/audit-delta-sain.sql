/* <ifBeginTransaction>1<ifCreateFunction>0<ifCreateFile>0<ifCreateEraseProc>0<ifAlterTable>0<ifCreateIndex>0<ifDropEraseProc>0<ifDropFile>0<ifMoveTable>0<ifGarnissage>0 */
GO
/* <ifAlterTable>1<ifTableName>CLI<ifAlterTableDropColumn>0<ifCreateIndex>0<ifDropIndex>0 */
ALTER TABLE [dbo].[CLI] ADD [SUIVICOMFL] numeric(1,0) default 0 NOT NULL
GO
/* <ifCreateIndex>1<ifTableName>CLI<ifIndexName>INDEX_SUIVI */
CREATE NONCLUSTERED INDEX [INDEX_SUIVI] ON [dbo].[CLI] ([DOS],[SUIVICOMFL],[CLI_ID])
GO
/* <ifCreateEraseProc>1<ifTableName>CLI */
CREATE PROCEDURE [dbo].[ERASE_CLI] AS TRUNCATE TABLE [dbo].[CLI]
GO
/* <ifCommitTransaction>1<ifCreateFunction>0<ifCreateFile>0<ifCreateEraseProc>0<ifAlterTable>0<ifCreateIndex>0<ifDropEraseProc>0<ifDropFile>0<ifMoveTable>0<ifGarnissage>0 */
GO
