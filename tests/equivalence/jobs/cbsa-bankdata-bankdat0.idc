  DELETE CBSA.CICSBSA.ABNDFILE
  SET MAXCC=0
  DEFINE CLUSTER (NAME(CBSA.CICSBSA.ABNDFILE)-
                     CYL(6 6) -
                     KEYS(12 0) -
                     RECORDSIZE(681 681) -
                     SHAREOPTIONS(2 3) -
                     INDEXED -
                     LOG(NONE) -
                     REUSE -
                     FREESPACE(3 3))-
            DATA (NAME(CBSA.CICSBSA.ABNDFLE.DATA) -
                 ) -
            INDEX (NAME(CBSA.CICSBSA.ABNDFILE.INDEX) -
                 )
