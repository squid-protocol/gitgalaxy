  DELETE CBSA.CICSBSA.CUSTOMER
  SET MAXCC=0
   DEFINE CLUSTER (NAME(CBSA.CICSBSA.CUSTOMER)-
                      CYL(50 50) -
                      KEYS(16 4) -
                      RECORDSIZE(259,259) -
                      SHAREOPTIONS(2 3) -
                      INDEXED -
                       -
                      LOG(UNDO) -
                       -
                       -
                     ) -
             DATA (NAME(CBSA.CICSBSA.CUSTOMER.DATA) -
                  ) -
             INDEX (NAME(CBSA.CICSBSA.CUSTOMER.INDEX) -
                  )
